#!/usr/bin/env bash
. "$TABPRO_LIB/common.sh"
python3 -I "$TABPRO_FIX_DIR/grid.py" revert "$(user_state_dir)/app-grid.prev.json" "$DRY"
