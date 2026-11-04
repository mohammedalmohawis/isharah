"""Versioned inference assets and integrity checks; no ML imports required."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Asset identities are fixed independently of where an authorized copy is stored.
ASSETS = (
    ('models/STTransformer-30epochs-signs_502_s_4_6.pth.onnx', '20d59d275983dd566bd520403441252ed1c4fded2d58bcddde58ccfa8d36d271'),
    ('landmarkers/face_landmarker.task', '64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff'),
    ('landmarkers/hand_landmarker.task', 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'),
    ('landmarkers/pose_landmarker.task', '5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1'),
)


def verified_asset(path: Path, expected_sha256: str) -> bool:
    if not path.is_file() or path.stat().st_size < 1024:
        return False
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest() == expected_sha256


def missing_assets(root: Path = ROOT) -> list[str]:
    return [name for name, digest in ASSETS if not verified_asset(root / name, digest)]
