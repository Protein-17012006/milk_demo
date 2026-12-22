"""SAM 3 as the auto-labeller's box source B: every can in the product region, found by the word "can", no flavour.

Chosen by hoang on 16/12 because it misses the fewest cans: on the 10 held-out segments of run train-20261213-1636 its
boxes and the detector's own covered every can the truth holds. The model runs once per frame, on the crop of the
product region, and keeps the boxes it scores SAM3_CONF or more. That limit was picked on those same 10 segments, and
the crop is fixed: a shelf that moves out of the region is not found.

The counting worker asks it too, for the cans its detector misses (sam3_serve.py).

Runs in .venv-sam3 on the counting machine (transformers 5; .venv-label's transformers has no SAM 3), in one process
with the Slide detector. The weights are a folder on disk, given by its path: the loop runs as SYSTEM, which sees no
user's Hugging Face cache, and nothing is ever downloaded.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from training.store_view.proposers import Proposal

SAM3_PROMPT = "can"
SAM3_CONF = 0.6
SAM3_MASK = 0.5


def proposals_of(boxes, scores, region: tuple[int, int, int, int]) -> list[Proposal]:
    """Boxes x0 y0 x1 y1 in the region's crop as source B proposals in frame pixels."""
    x0, y0 = region[:2]
    return [
        Proposal("B", (bx0 + x0, by0 + y0, bx1 - bx0, by1 - by0), float(score), None)
        for (bx0, by0, bx1, by1), score in zip(boxes, scores, strict=True)
    ]


class Sam3Boxes:
    """SAM 3 loaded once from its folder. find(picture) gives the cans of any picture, frame(image) those of the product
    region of a whole frame (both BGR, as cv2 reads them)."""

    def __init__(self, folder: str, region: tuple[int, int, int, int] | None = None) -> None:
        if not (Path(folder) / "config.json").is_file():
            raise FileNotFoundError(f"SAM 3's weights folder {folder} has no config.json")
        import torch
        from transformers import Sam3Model, Sam3Processor

        self._torch, self._region = torch, region
        self._device = "cuda" if torch.cuda.is_available() else "cpu"
        self._model = Sam3Model.from_pretrained(folder, local_files_only=True).to(self._device).eval()
        self._processor = Sam3Processor.from_pretrained(folder, local_files_only=True)

    def find(self, picture: np.ndarray) -> tuple[list[list[float]], list[float]]:
        """The boxes x0 y0 x1 y1 of the cans in the picture, in its own pixels, and their scores."""
        from PIL import Image

        rgb = Image.fromarray(np.ascontiguousarray(picture[:, :, ::-1]))
        inputs = self._processor(images=rgb, text=SAM3_PROMPT, return_tensors="pt").to(self._device)
        with self._torch.no_grad():
            outputs = self._model(**inputs)
        found = self._processor.post_process_instance_segmentation(
            outputs,
            threshold=SAM3_CONF,
            mask_threshold=SAM3_MASK,
            target_sizes=inputs.get("original_sizes").tolist(),
        )[0]
        return found["boxes"].tolist(), found["scores"].tolist()

    def frame(self, image: np.ndarray) -> list[Proposal]:
        x0, y0, x1, y1 = self._region
        return proposals_of(*self.find(image[y0:y1, x0:x1]), self._region)
