# Loaf Achieved

A tiny, earnest kitchen robot — flour-dusted face, apron handprint, chef hat
knocked sideways — proudly hoists its first sourdough: a grand golden loaf
that sags hilariously off the right edge of the board, shedding a crumb.

`main.py` (Python 3.13, standard library only, no network) draws the whole
scene with a small scanline rasterizer at 2x, box-downsamples it, and writes
a deterministic 1024x1024 PNG to `/output/entry.png`.

Run: `python3 main.py`
