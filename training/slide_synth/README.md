# Synthetic Slide tools

Recovered from the scratchpad of session 7ebdad91 (21/11), last versions 21/11 23:xx (they already include the later v4/v5 changes).
They were never in git before. `can_blender.py` and `can_scenes.py` import `bpy` and run inside Blender only.

Commands that made the v3 set. Its scenes were rendered by `can_scenes.py` as it was before the v4 additions (look-alike
cans of flavours without a model, and a lid/cap colour range of their own). The current script renders that way with
`--style v3`; its default, `--style v4`, keeps the v4 additions. So the render line for a v3-style set is:

- render: `can_scenes.py -- …labels …tex_all …scenes_v3 original145 sourcream150 cheese145 hot160 --count 1500 --seed 11|12 --hard --style v3`
- compose: `compose_dataset.py scenes_v3 dataset_v3 --backgrounds ../cctv_dataset/backgrounds@0.6 backgrounds_store@0.4 --cctv-dataset ../cctv_dataset --props ../cctv_dataset/props --occlude 0.35 --variants 2 --workers 32 --preview 40 --seed 3`
- train: `train_detector.py dataset_v3mix runs_v3 --model runs_v2/best.pt --hours 1.0 --imgsz 1280 --batch 12`
