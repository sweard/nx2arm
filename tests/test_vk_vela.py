"""Exercise the native frame handoff with an in-memory RIFE bridge and no device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import csrc

ANDROID = Path(__file__).resolve().parents[1] / 'nxnative/dm/android'


class VelaFrame(unittest.TestCase):
    def test_device_extensions_are_enabled_once(self):
        src = (ANDROID / 'gfx_vk_core.c').read_text(encoding='utf-8')
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
enum { VK_API_VERSION_1_3 = 1 };
static struct { struct { int apiVersion; } props; } V = {{1}};
static int packaged;
static const char *missing;
static int vk_vela_packaged(void) { return packaged; }
static int has_ext(int ex, int ne, const char *name) { return !missing || strcmp(name, missing); }
#define VKLOG(...) ((void)0)
static void check(int expect_vela) {
    int ex=0, ne=0;
''' + csrc.between(src, '    const char *want[] = ', '    // NVN vertex streams') + r'''
    int push = 0;
    for (unsigned i=0; i<non; ++i) {
        push += !strcmp(on[i], "VK_KHR_push_descriptor");
        for (unsigned j=0; j<i; ++j) assert(strcmp(on[i], on[j]));
    }
    assert(vela == expect_vela && push == expect_vela);
}
int main(void) {
    check(0); packaged=1; check(1);
    missing="VK_EXT_external_memory_dma_buf"; check(0);
}
'''
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc: self.skipTest('a C compiler is required')
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp) / 'check.c', Path(tmp) / 'check'
            c.write_text(code, encoding='utf-8')
            subprocess.run([cc, '-std=c11', str(c), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_midpoint_can_precede_acquire_and_is_discarded_on_resize(self):
        src = (ANDROID / 'gfx_vk_present.c').read_text(encoding='utf-8')
        code = r'''
#include <assert.h>
#include "framegen.h"
#include <stdint.h>
#include <string.h>
typedef int VkResult;
enum { VK_NULL_HANDLE=0, VK_SUCCESS=0, VK_TIMEOUT=2, VK_NOT_READY=1, VK_ERROR_OUT_OF_DATE_KHR=-1 };
static struct { int dev; } V;
static int g_swap, g_acq[1], present_backend, replies[2], pos, resize, lost;
static char events[12];
static void note(char c) { events[strlen(events)] = c; }
static int vkAcquireNextImageKHR(int d,int s,uint64_t w,int a,int f,uint32_t *i) { note('A'); return replies[pos++]; }
static void swap_destroy(void) { note('D'); }
static int swap_make(void) { note('S'); return resize; }
static void framegen_forget(void) { ++lost; }
#define VKRED_ONCE(...) ((void)0)
static void lat_mark(uint64_t t,int stage) { assert(stage==2); }
''' + csrc.function(src, 'static int acquire_present_slot(') + csrc.between(
            src, 'enum { PRESENT_REAL, PRESENT_CAPTURE', 'static enum present_result present_window(') + r'''
static int run(int mode, int backend, int first, int second, int rebuild) {
    uint64_t ticket=3, wt=200; uint32_t k=0;
    memset(events,0,sizeof events); pos=0; lost=0; resize=rebuild;
    present_backend=backend; replies[0]=first; replies[1]=second;
''' + csrc.between(src, '    int defer_slot = ', '    int cx = crop ?') + r'''
    note(mode==PRESENT_CAPTURE ? 'M' : 'R');
''' + csrc.between(src, '    if (defer_slot) {', '    vkResetFences(V.dev, 1, &g_pfence[k]);') + r'''
    return PRESENT_SUBMITTED;
}
int main(void) {
    assert(run(PRESENT_CAPTURE,FG_RIFE_ULTRA_FAST,0,0,1)==PRESENT_SUBMITTED && !strcmp(events,"MA"));
    assert(run(PRESENT_CAPTURE,FG_RIFE_QUALITY,0,0,1)==PRESENT_SUBMITTED && !strcmp(events,"MA"));
    assert(run(PRESENT_CAPTURE,1,0,0,1)==PRESENT_SUBMITTED && !strcmp(events,"AM"));
    assert(run(PRESENT_REAL,FG_RIFE_ULTRA_FAST,0,0,1)==PRESENT_SUBMITTED && !strcmp(events,"AR"));
    assert(run(PRESENT_CAPTURE,FG_RIFE_ULTRA_FAST,VK_ERROR_OUT_OF_DATE_KHR,0,1)==PRESENT_SUBMITTED && !strcmp(events,"MADSAR"));
    assert(run(PRESENT_CAPTURE,FG_RIFE_ULTRA_FAST,VK_ERROR_OUT_OF_DATE_KHR,0,0)==PRESENT_FAILED && lost && !strcmp(events,"MADS"));
    assert(run(PRESENT_CAPTURE,FG_RIFE_ULTRA_FAST,VK_TIMEOUT,0,1)==PRESENT_FAILED && lost && !strcmp(events,"MA"));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            c = Path(directory) / 'acquire.c'
            c.write_text(code, encoding='utf-8')
            cc = shutil.which('cc') or shutil.which('clang')
            if not cc: self.skipTest('a C compiler is required')
            subprocess.run([cc, '-std=gnu11', '-I', str(ANDROID), str(c), '-o', str(c.with_suffix(''))], check=True)
            subprocess.run([str(c.with_suffix(''))], check=True)

    def test_source_format_crop_and_history(self):
        src = (ANDROID / 'vela_framegen.c').read_text(encoding='utf-8')
        code = r'''
#include <assert.h>
#include "framegen.h"
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
typedef int VkImage, VkImageView, VkFormat, VkResult, VkCommandBuffer, VkFence;
typedef struct { int x,y,z; } VkOffset3D;
typedef struct { unsigned width,height; } VkExtent2D;
enum { VK_FORMAT_UNDEFINED, VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_R8G8B8A8_SRGB, VK_FORMAT_B8G8R8A8_UNORM,
       VK_FORMAT_B8G8R8A8_SRGB, VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_FORMAT_A2R10G10B10_UNORM_PACK32,
       VK_FORMAT_A8B8G8R8_UNORM_PACK32, VK_FORMAT_A8B8G8R8_SRGB_PACK32 };
enum { VK_IMAGE_LAYOUT_GENERAL=1, VK_IMAGE_ASPECT_COLOR_BIT=1, VK_IMAGE_USAGE_TRANSFER_SRC_BIT=1 };
typedef struct { VkImage img; VkFormat fmt; int layout,samples,layers,d,aspect,usage; unsigned w,h; } vkimg_t;
#define VKLOG(...) ((void)0)
''' + csrc.between(src, 'enum { VELA_RIFE_QUALITY', 'static _Atomic int available;') + r'''
static _Atomic int available=(1<<FG_RIFE_ULTRA_FAST)|(1<<FG_RIFE_QUALITY);
static uint64_t history_ticket;
static VkOffset3D history_crop[2];
static VkFormat history_fmt;
static struct { VkImage image; VkImageView view; } midpoint={7,8};
static int calls, pair, fail, mode=FG_RIFE_ULTRA_FAST;
static double fence_ms;
static int power_on_calls, power_off_calls;
static void vk_vela_power(int on) { if (on) ++power_on_calls; else ++power_off_calls; }
static double clock_ms(void) { return 0; }
static void profile_frame(const vela_fg_output *out, double elapsed) { (void)out; (void)elapsed; }
static VkFormat expected;
static VkResult submit(VkCommandBuffer cb,VkFence fence) { (void)cb;(void)fence;return 0; }
static int infer(int id,const vela_fg_input *in,VkFormat fmt,VkResult (*submission)(VkCommandBuffer,VkFence),vela_fg_output *out) {
    assert(id==(mode==FG_RIFE_QUALITY ? 2 : 4));
    assert(submission==submit && fmt==expected && in->source==3 && in->concurrent==0);
    assert(in->crop[0].y==5 && in->crop[1].y==55 && in->target.width==90 && in->target.height==50);
    calls++; pair=in->interpolate;
    if (pair) { out->image=in->midpoint; out->view=in->midpoint_view; }
    return !fail;
}
static __typeof__(&infer) interpolate_model=infer;
static int open_bridge(void) { assert(0); return 0; }
static int output_size(VkExtent2D extent) { (void)extent;return 1; }
''' + csrc.between(src, 'void vk_vela_forget(', 'static int unpack(') + src[src.index('static int color32('):] + csrc.between(
            (ANDROID / 'gfx_vk_tex.c').read_text(encoding='utf-8'), 'static VkFormat srgb_twin(', '// the uint (sint)') + r'''
int main(void) {
    vkimg_t im={3,VK_FORMAT_A2B10G10R10_UNORM_PACK32,1,1,1,1,1,1,128,64};
    VkOffset3D crop[2]={{1,55,0},{91,5,1}};
    VkImage image=0; VkImageView view=0; expected=VK_FORMAT_R8G8B8A8_UNORM;
    assert(vk_vela_frame(mode,&im,expected,crop,1,1,&image,&view) && !pair && !image);
    assert(power_on_calls == 0);
    assert(vk_vela_frame(mode,&im,expected,crop,2,1,&image,&view) && pair && image==7 && view==8);
    assert(power_on_calls == 1);
    assert(vk_vela_frame(mode,&im,expected,crop,4,1,&image,&view) && !pair && !image);
    crop[0].x++; crop[1].x++;
    assert(vk_vela_frame(mode,&im,expected,crop,5,1,&image,&view) && !pair);
    vk_vela_forget(); mode=FG_RIFE_QUALITY;
    assert(vk_vela_frame(mode,&im,expected,crop,6,1,&image,&view) && !pair);
    expected=VK_FORMAT_UNDEFINED;
    assert(vk_vela_frame(mode,&im,im.fmt,crop,7,1,&image,&view) && !pair);
    im.usage=0;
    assert(!vk_vela_frame(mode,&im,im.fmt,crop,8,1,&image,&view) && calls==6 && !history_ticket);
    im.usage=1; fail=1;
    assert(!vk_vela_frame(mode,&im,im.fmt,crop,9,1,&image,&view) && available==(1<<FG_RIFE_ULTRA_FAST) && !history_ticket);
    assert(power_off_calls == 1);

    assert(vk_window_capture_format(im.fmt,VK_FORMAT_R8G8B8A8_UNORM)==VK_FORMAT_R8G8B8A8_UNORM);
    assert(vk_window_capture_format(im.fmt,VK_FORMAT_UNDEFINED)==VK_FORMAT_UNDEFINED);
    const VkFormat windows[]={VK_FORMAT_R8G8B8A8_SRGB,VK_FORMAT_B8G8R8A8_UNORM};
    const VkFormat backing[]={VK_FORMAT_R8G8B8A8_UNORM,VK_FORMAT_B8G8R8A8_SRGB};
    available=(1<<FG_RIFE_ULTRA_FAST)|(1<<FG_RIFE_QUALITY);
    fail=0; expected=VK_FORMAT_UNDEFINED;
    for (int i=0;i<2;i++) {
        mode=i ? FG_RIFE_QUALITY : FG_RIFE_ULTRA_FAST;
        im.fmt=backing[i];
        VkFormat capture=vk_window_capture_format(im.fmt,windows[i]);
        assert(capture==im.fmt);
        assert(vk_vela_frame(mode,&im,capture,crop,10+2*i,1,&image,&view) && !pair);
        assert(vk_vela_frame(mode,&im,capture,crop,11+2*i,1,&image,&view) && pair);
    }
}
'''
        with tempfile.TemporaryDirectory() as directory:
            c = Path(directory) / 'check.c'
            out = c.with_suffix('')
            c.write_text(code, encoding='utf-8')
            cc = shutil.which('cc') or shutil.which('clang')
            if not cc: self.skipTest('a C compiler is required')
            subprocess.run([cc, '-std=gnu11', '-I', str(ANDROID), str(c), '-o', str(out)], check=True)
            subprocess.run([str(out)], check=True)
