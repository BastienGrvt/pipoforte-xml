"""PDF pages -> test images, clean or made to look like a phone photo (tilt, shadow, blur, JPEG).

python eval/render.py in.pdf out-prefix [--photo] page ...    (pages counted from 1)
"""

import sys
import zlib

import cv2
import numpy as np
import pypdfium2


def photo(image: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    h, w = image.shape[:2]
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    moved = corners + rng.uniform(-0.03, 0.03, (4, 2)).astype(np.float32) * [w, h]
    moved = (moved * 0.94 + np.float32([w, h]) * 0.03).astype(np.float32)
    image = cv2.warpPerspective(image, cv2.getPerspectiveTransform(corners, moved), (w, h), borderValue=(120, 130, 140))
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    angle = rng.uniform(0, 2 * np.pi)
    ramp = (np.cos(angle) * x / w + np.sin(angle) * y / h)
    light = 0.62 + 0.38 * (ramp - ramp.min()) / (ramp.max() - ramp.min())
    image = cv2.GaussianBlur(image, (0, 0), rng.uniform(0.6, 1.2)).astype(np.float32) * light[..., None]
    image += rng.normal(0, 5, image.shape)
    ok, data = cv2.imencode(".jpg", np.clip(image, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 70])
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def main(pdf: str, prefix: str, *rest: str) -> None:
    as_photo = "--photo" in rest
    document = pypdfium2.PdfDocument(pdf)
    for number in (int(r) for r in rest if not r.startswith("--")):
        if number > len(document):
            continue
        page = document[number - 1]
        scale = 2400 / max(page.get_size())
        image = page.render(scale=scale).to_numpy()[..., :3].copy()
        if image.ndim == 2 or image.shape[2] == 1:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        name = f"{prefix}-{number:03d}"
        cv2.imwrite(f"{name}.jpg", photo(image, zlib.crc32(name.encode())) if as_photo else image)


if __name__ == "__main__":
    main(*sys.argv[1:])
