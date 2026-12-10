// Vela Package 40 RIFE 2x. The optional Android bridge owns the selected graph and its inference buffers.
#include "gfx_vk_vela.h"
#include "gfx_vk_lsfg.h"
#include <android/asset_manager.h>
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/system_properties.h>
#include <time.h>
#include <unistd.h>

extern pthread_mutex_t g_vk_queue_mu;
extern AAssetManager *dm_front_assets(void);
extern const char *dm_front_private_dir(void);

// BananaNative vela.h C ABI. These model IDs are independent of our saved menu values.
enum { VELA_RIFE_QUALITY = 2, VELA_RIFE_ULTRA_FAST = 4 };
typedef struct {
    VkImage source;
    VkOffset3D crop[2];
    uint64_t ticket;
    int interpolate, concurrent;
    VkExtent2D target;
    VkImage midpoint;
    VkImageView midpoint_view;
} vela_fg_input;
typedef struct {
    VkImage image;
    VkImageView view;
    double pack_ms, htp_queue_ms, htp_ms;
    uint64_t htp_overlaps;
    int busy;
} vela_fg_output;

static _Atomic int available;
static PFN_vkGetInstanceProcAddr get_instance;
static int (*interpolate_model)(int, const vela_fg_input *, VkFormat, VkResult (*)(VkCommandBuffer, VkFence), vela_fg_output *);
static frame_image midpoint;
static VkExtent2D size;
static uint64_t history_ticket;
static VkOffset3D history_crop[2];
static VkFormat history_fmt;
static const char *const files[] = {"rife415_lite_224x128_pyr_gs16_b23.bin", "rife415_lite_288x160_pyr_gs16_b23.bin",
                                    "pack_mlfi_qrgb.spv", "pack_rife.spv", "decode_mlfi_s1.spv", "decode_rife.spv", "warp_mlfi.spv"};

int vk_vela_packaged(void) {
    char soc[PROP_VALUE_MAX] = "";
    __system_property_get("ro.soc.model", soc);
    if (strcasecmp(soc, "SM8850")) return 0;
    AAssetManager *manager = dm_front_assets();
    if (!manager) return 0;
    for (unsigned i = 0; i < sizeof files / sizeof *files; i++) {
        char key[96];
        snprintf(key, sizeof key, "vela/fg/rife/%s", files[i]);
        AAsset *asset = AAssetManager_open(manager, key, AASSET_MODE_UNKNOWN);
        if (!asset) return 0;
        AAsset_close(asset);
    }
    return 1;
}
void vk_vela_configure(PFN_vkGetInstanceProcAddr loader) {
    get_instance = loader;
    atomic_store(&available, (1 << FG_RIFE_ULTRA_FAST) | (1 << FG_RIFE_QUALITY));
}
int vk_vela_modes(void) { return atomic_load(&available); }
void vk_vela_forget(void) { history_ticket = 0; }
int vk_vela_has_history(uint64_t ticket, VkFormat fmt, const VkOffset3D crop[2]) {
    return history_ticket && ticket == history_ticket + 1 && fmt == history_fmt && !memcmp(crop, history_crop, sizeof history_crop);
}

static int unpack(const char *dir, const char *name) {
    char key[96], path[PATH_MAX];
    snprintf(key, sizeof key, "vela/fg/rife/%s", name);
    if (snprintf(path, sizeof path, "%s/%s", dir, name) >= (int)sizeof path) return 0;
    AAsset *asset = AAssetManager_open(dm_front_assets(), key, AASSET_MODE_STREAMING);
    if (!asset) return 0;
    FILE *dst = fopen(path, "wb");
    int ok = 0;
    if (dst) {
        char block[16384];
        int n;
        while ((n = AAsset_read(asset, block, sizeof block)) > 0) {
            if (fwrite(block, 1, n, dst) != (size_t)n) break;
        }
        ok = fclose(dst) == 0 && n == 0;
    }
    AAsset_close(asset);
    return ok;
}

// Only the present thread uses this bridge. Separate the time blocked on its Vulkan
// fences from QNN graphExecute, without adding a fence or serializing a submission.
static double fence_ms;
static double clock_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}
static VKAPI_ATTR VkResult VKAPI_CALL time_fence(VkDevice device, uint32_t count, const VkFence *fences,
                                                 VkBool32 all, uint64_t timeout) {
    double begin = clock_ms();
    VkResult result = vkWaitForFences(device, count, fences, all, timeout);
    fence_ms += clock_ms() - begin;
    return result;
}
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL bridge_proc(VkDevice device, const char *name) {
    if (!strcmp(name, "vkWaitForFences")) return (PFN_vkVoidFunction)time_fence;
    return vkGetDeviceProcAddr(device, name);
}
static void profile_frame(const vela_fg_output *out, double elapsed) {
    static unsigned n;
    static double pack, fence, lock, htp, total;
    if (!out->image) return;
    pack += out->pack_ms; fence += fence_ms; lock += out->htp_queue_ms; htp += out->htp_ms; total += elapsed;
    if (++n == 120) {
        VKLOG("[fg] Vela %u midpoints, ms/frame: pack %.2f (GPU fence %.2f), HTP lock %.2f, graphExecute %.2f, bridge total %.2f",
              n, pack / n, fence / n, lock / n, htp / n, total / n);
        n = 0; pack = fence = lock = htp = total = 0;
    }
}
static int open_bridge(void) {
    typedef int (*init_fn)(VkInstance, VkPhysicalDevice, VkDevice, uint32_t, PFN_vkGetInstanceProcAddr,
                           PFN_vkGetDeviceProcAddr, const char *);
    const char *base = dm_front_private_dir();
    char root[PATH_MAX], fg[PATH_MAX], rife[PATH_MAX];
    if (!base || snprintf(root, sizeof root, "%s/vela", base) >= (int)sizeof root ||
        snprintf(fg, sizeof fg, "%s/fg", root) >= (int)sizeof fg ||
        snprintf(rife, sizeof rife, "%s/rife", fg) >= (int)sizeof rife) return 0;
    if ((mkdir(root, 0700) && errno != EEXIST) || (mkdir(fg, 0700) && errno != EEXIST) ||
        (mkdir(rife, 0700) && errno != EEXIST)) return 0;
    for (unsigned i = 0; i < sizeof files / sizeof *files; i++) if (!unpack(rife, files[i])) return 0;
    void *lib = dlopen("libbanana_vela.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { VKLOG("[RED] Vela bridge: %s", dlerror()); return 0; }
    init_fn init = (init_fn)dlsym(lib, "vela_init");
    typeof(interpolate_model) interpolate = dlsym(lib, "vela_interpolate_model");
    if (!interpolate || !init || !init(V.inst, V.pd, V.dev, V.qf, get_instance, bridge_proc, root)) {
        dlclose(lib);
        return 0;
    }
    interpolate_model = interpolate;
    return 1;
}

static VkResult submit(VkCommandBuffer cb, VkFence fence) {
    VkSubmitInfo info = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cb};
    pthread_mutex_lock(&g_vk_queue_mu);
    VkResult rc = vkQueueSubmit(V.q, 1, &info, fence);
    pthread_mutex_unlock(&g_vk_queue_mu);
    return rc;
}

static int output_size(VkExtent2D next) {
    if (size.width == next.width && size.height == next.height) return 1;
    if (midpoint.image) {
        // Earlier present submissions can still sample the old output.
        pthread_mutex_lock(&g_vk_queue_mu);
        VkResult rc = vkQueueWaitIdle(V.q);
        pthread_mutex_unlock(&g_vk_queue_mu);
        if (rc != VK_SUCCESS) return 0;
        vk_fg_destroy_image(&midpoint);
    }
    size = (VkExtent2D){0};
    vk_vela_forget();
    if (vk_fg_create_image(&midpoint, next, VK_FORMAT_R8G8B8A8_UNORM,
            VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT) != VK_SUCCESS) {
        vk_fg_destroy_image(&midpoint);
        return 0;
    }
    size = next;
    return 1;
}

static int color32(VkFormat fmt) {
    return fmt == VK_FORMAT_R8G8B8A8_UNORM || fmt == VK_FORMAT_R8G8B8A8_SRGB ||
           fmt == VK_FORMAT_B8G8R8A8_UNORM || fmt == VK_FORMAT_B8G8R8A8_SRGB ||
           fmt == VK_FORMAT_A2B10G10R10_UNORM_PACK32 || fmt == VK_FORMAT_A2R10G10B10_UNORM_PACK32;
}
int vk_vela_accepts(const vkimg_t *im, VkFormat fmt) {
    return im && color32(fmt) && color32(im->fmt) && im->layout == VK_IMAGE_LAYOUT_GENERAL &&
           im->samples == 1 && im->layers == 1 && im->d == 1 && im->aspect == VK_IMAGE_ASPECT_COLOR_BIT &&
           (im->usage & VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
}
int vk_vela_frame(int mode, vkimg_t *im, VkFormat fmt, const VkOffset3D crop[2], uint64_t ticket,
                  int interpolate, VkImage *image, VkImageView *view) {
    // Only NVN color windows are offered to RIFE. GL imports may lack transfer usage.
    int x = crop[0].x, x1 = crop[1].x, y = crop[0].y, y1 = crop[1].y;
    if (y > y1) { int tmp = y; y = y1; y1 = tmp; }
    if (!ticket || !vk_vela_accepts(im, fmt) || x < 0 || y < 0 || x1 <= x || y1 <= y ||
        (uint32_t)x1 > im->w || (uint32_t)y1 > im->h) { vk_vela_forget(); return 0; }
    if (!interpolate_model && !open_bridge()) {
        atomic_store(&available, 0);
        goto fail;
    }
    VkExtent2D extent = {(uint32_t)(x1 - x), (uint32_t)(y1 - y)};
    if (!output_size(extent)) goto fail;
    vela_fg_input input = {.source = im->img, .crop = {{x, y, 0}, {x1, y1, 1}}, .ticket = ticket,
        .interpolate = interpolate && vk_vela_has_history(ticket, fmt, crop), .target = extent,
        .midpoint = midpoint.image, .midpoint_view = midpoint.view};
    vela_fg_output out = {0};
    if (input.interpolate) vk_vela_power(1);
    double begin = clock_ms();
    fence_ms = 0;
    int model = mode == FG_RIFE_QUALITY ? VELA_RIFE_QUALITY : VELA_RIFE_ULTRA_FAST;
    if (!interpolate_model(model, &input, fmt != im->fmt ? fmt : VK_FORMAT_UNDEFINED, submit, &out)) goto fail;
    profile_frame(&out, clock_ms() - begin);
    static int reported_mode;
    if (out.image && reported_mode != mode) {
        VKLOG("[fg] Vela %s first midpoint %ux%u: pack %.2f ms, HTP queue %.2f ms, inference %.2f ms",
              fg_rife_name(mode), extent.width, extent.height, out.pack_ms, out.htp_queue_ms, out.htp_ms);
        reported_mode = mode;
    }
    history_ticket = ticket;
    history_fmt = fmt;
    memcpy(history_crop, crop, sizeof history_crop);
    *image = out.image; *view = out.view;
    return 1;
fail:
    vk_vela_power(0);
    VKLOG("[RED] Vela %s could not prepare or submit a frame; resuming real frames", fg_rife_name(mode));
    atomic_fetch_and(&available, ~(1 << mode));
    vk_vela_forget();
    return 0;
}
