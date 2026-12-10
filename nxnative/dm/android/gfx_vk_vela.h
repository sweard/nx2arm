// The optional X9U bridge uses the active driver's dispatch table and submits on the present queue.
#pragma once
#include "gfx_vk.h"
#include "framegen.h"

#ifdef DM_VELA_PLAY
int vk_vela_packaged(void);
void vk_vela_configure(PFN_vkGetInstanceProcAddr get_instance);
int vk_vela_modes(void);
void vk_vela_power(int on);
void vk_vela_forget(void);
int vk_vela_accepts(const vkimg_t *source, VkFormat format);
int vk_vela_has_history(uint64_t ticket, VkFormat fmt, const VkOffset3D crop[2]);
int vk_vela_frame(int mode, vkimg_t *source, VkFormat window_format, const VkOffset3D crop[2], uint64_t ticket,
                  int interpolate, VkImage *midpoint, VkImageView *view);
#else
static inline int vk_vela_packaged(void) { return 0; }
static inline void vk_vela_configure(PFN_vkGetInstanceProcAddr get_instance) {}
static inline int vk_vela_modes(void) { return 0; }
static inline void vk_vela_power(int on) {}
static inline void vk_vela_forget(void) {}
static inline int vk_vela_accepts(const vkimg_t *source, VkFormat format) { return 0; }
static inline int vk_vela_has_history(uint64_t ticket, VkFormat fmt, const VkOffset3D crop[2]) { return 0; }
static inline int vk_vela_frame(int mode, vkimg_t *source, VkFormat window_format, const VkOffset3D crop[2], uint64_t ticket,
                  int interpolate, VkImage *midpoint, VkImageView *view) { return 0; }
#endif
