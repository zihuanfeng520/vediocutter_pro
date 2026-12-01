"""Centralized design tokens for VideoCutter Pro (DaVinci / Frame.io / Linear dark theme)."""

# 3-layer neutral dark surfaces
BG_WINDOW = "#0E0F12"
BG_PANEL = "#15171B"
BG_CARD = "#1C1F25"
BG_HOVER = "#232730"
BG_ACTIVE = "#282D37"

# Subtle 1px borders
BORDER = "#262A31"
BORDER_SUBTLE = "#1E2128"

# Typography colors
TEXT_PRIMARY = "#E8EAED"
TEXT_SECONDARY = "#8B919C"
TEXT_MUTED = "#5D636F"
TEXT_DISABLED = "#4A4F59"

# Single brand accent (soft pro teal)
ACCENT = "#3DD6C0"
ACCENT_HOVER = "#52E2CD"
ACCENT_PRESSED = "#2BB8A3"
ACCENT_TEXT = "#0A1412"
ACCENT_FILL_20 = "rgba(61, 214, 192, 51)"   # 20% alpha for QColor / QSS
ACCENT_FILL_12 = "rgba(61, 214, 192, 0.12)"
ACCENT_GLOW = "rgba(61, 214, 192, 0.28)"

# Semantic colors (danger ONLY for delete/cancel; muted amber ONLY for warnings)
DANGER = "#E5484D"
DANGER_HOVER = "#F25A5F"
DANGER_SOFT = "rgba(229, 72, 77, 0.14)"

WARN = "#D9A036"
WARN_BG = "#1B1812"
WARN_BORDER = "#4B3B1B"

# Spacing scale (multiples of 4)
SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16
SPACE_XL = 24

# Corner radii
RADIUS_SM = 6
RADIUS_MD = 8
RADIUS_PILL = 12

# Fonts
FONT_FAMILY = '"Segoe UI Variable", "Microsoft JhengHei UI", "Segoe UI", sans-serif'
FONT_MONO = '"Cascadia Mono", "Consolas", monospace'
