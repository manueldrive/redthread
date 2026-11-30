"""Composite a real TV screenshot into a photographed TV so it reads as on-screen:
perspective, depth-of-field blur matched to the bezel edge, emissive exposure and
white balance, vignetting toward the bezel, a soft lamp reflection, light spill on
the wall, and grain matched to the photo."""
import cv2, numpy as np

def composite(photo, screen, quad, sigma, noise, bezel=0.012, spill=0.22, sheen=(0.10, 0.62), seed=1):
    im = photo.astype(np.float32); H, W = im.shape[:2]
    s = screen.astype(np.float32); h, w = s.shape[:2]
    q = np.float32(quad)
    # pull the corners in to leave the TV's own black bezel
    c = q.mean(0); tvw = np.linalg.norm(q[1] - q[0])
    inset = bezel * tvw
    qi = np.float32([p + (c - p) / np.linalg.norm(c - p) * inset * 1.25 for p in q])
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), qi)

    # how a lit panel photographs in a dim, warm room: a touch cooler than the room,
    # highlights rolled off, blacks lifted by glare
    s = s / 255.0
    s = np.power(s, 1.12)              # panels in a dim room read a little contrastier
    s = 1 - np.exp(-s * 1.6)           # soft shoulder, nothing clips to pure white
    s = s / (1 - np.exp(-1.6))
    s = s * 0.86 + 0.012               # a little glare lifts the blacks, not a wash
    s *= np.array([1.03, 1.0, 0.96], np.float32)   # BGR: a touch cooler than the warm walls
    gray = s.mean(2, keepdims=True); s = gray + (s - gray) * 1.08
    # gentle falloff toward the edges of the panel (off-axis viewing)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vx = (xx / w - .5) * 2; vy = (yy / h - .5) * 2
    s *= (1 - 0.10 * (vx ** 2) - 0.14 * (vy ** 2))[..., None]
    # faint diagonal reflection of the room lamp on the glass
    t = (xx / w * 0.9 + yy / h * 0.6)
    band = np.exp(-((t - sheen[1]) ** 2) / 0.02) * sheen[0]
    s = s + band[..., None] * np.array([0.85, 0.9, 1.0], np.float32)
    s = np.clip(s, 0, 1) * 255

    war = cv2.warpPerspective(s, M, (W, H), flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(np.ones((h, w), np.float32), M, (W, H), flags=cv2.INTER_LINEAR)
    # depth of field: same blur as the bezel edge in the photo
    if sigma > 0.3:
        war = cv2.GaussianBlur(war * mask[..., None], (0, 0), sigma)
        mb = cv2.GaussianBlur(mask, (0, 0), sigma)
        war = war / np.maximum(mb, 1e-3)[..., None]
        mask = cv2.GaussianBlur(mask, (0, 0), max(0.6, sigma * 0.55))
    m3 = mask[..., None]
    out = im * (1 - m3) + war * m3

    # light spilling onto the wall and furniture around the set
    glow = cv2.GaussianBlur(war * m3, (0, 0), tvw * 0.09)
    falloff = cv2.GaussianBlur(mask, (0, 0), tvw * 0.12)
    out += glow * (1 - m3) * spill * np.clip(falloff * 2.2, 0, 1)[..., None]

    # grain to match the photo
    rng = np.random.default_rng(seed)
    g = rng.normal(0, noise, (H, W)).astype(np.float32)
    g = cv2.GaussianBlur(g, (0, 0), 0.6) * 1.6
    out += (g * m3[..., 0])[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)
