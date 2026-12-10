#pragma once

// Saved framegen_mode values. The original NPU selection (2) now uses Ultra Fast.
enum { FG_OFF, FG_LSFG, FG_RIFE_ULTRA_FAST, FG_RIFE_QUALITY, FG_MODE_COUNT };
static inline int fg_is_npu(int mode) { return mode == FG_RIFE_ULTRA_FAST || mode == FG_RIFE_QUALITY; }
static inline const char *fg_rife_name(int mode) { return mode == FG_RIFE_QUALITY ? "RIFE Quality" : "RIFE Ultra Fast"; }
