from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Literal, Optional, Tuple
from shapely.geometry import Polygon, box

app = FastAPI(title="Calepinage API", version="0.1")

# CORS (utile surtout si tu testes via web)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # en prod on restreindra
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Sécurité simple (pour commencer) ----
API_KEY = "CHANGE-MOI"

class TileConfig(BaseModel):
    width: int          # mm
    height: int         # mm
    joint: int          # mm

class CalepinageRequest(BaseModel):
    mode: Literal["economique", "esthetique"]
    points: List[Tuple[float, float]]         # polygone pièce (mm)
    tile: TileConfig
    step_scan_mm: int = 50                    # précision scan (50mm)
    min_cut_ratio: float = 1/3                # règle esthétique
    loss_cap_percent: Optional[float] = None  # ex: 15 pour plafonner

class CalepinageResponse(BaseModel):
    mode: str
    origin_dx: int
    origin_dy: int
    full_count: int
    cut_count: int
    tiles_to_order: int
    piece_area_m2: float
    ordered_area_m2: float
    loss_percent: float
    min_cut_mm: float

def compute_calepinage(piece: Polygon, tile_w: int, tile_h: int, joint: int, x0: float, y0: float):
    step_x = tile_w + joint
    step_y = tile_h + joint

    full_tiles = 0
    cut_tiles = 0
    cut_sizes = []

    minx, miny, maxx, maxy = piece.bounds

    # marge pour ne pas "oublier" des bandes quand dx/dy > 0
    start_x = x0 - step_x * 2
    start_y = y0 - step_y * 2
    end_x = maxx + step_x * 2
    end_y = maxy + step_y * 2

    y = start_y
    while y < end_y:
        x = start_x
        while x < end_x:
            t = box(x, y, x + tile_w, y + tile_h)
            if piece.contains(t):
                full_tiles += 1
            elif piece.intersects(t):
                inter = piece.intersection(t)
                if not inter.is_empty:
                    cut_tiles += 1
                    # approx taille mini de coupe (bounds intersection)
                    ix1, iy1, ix2, iy2 = inter.bounds
                    cut_sizes.append(min(ix2 - ix1, iy2 - iy1))
            x += step_x
        y += step_y

    min_cut = min(cut_sizes) if cut_sizes else float(tile_w)
    return full_tiles, cut_tiles, min_cut

@app.post("/calepinage", response_model=CalepinageResponse)
def calepinage(req: CalepinageRequest, x_api_key: str = Header(default="")):
    # sécurité simple
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")

    piece = Polygon(req.points)
    if not piece.is_valid or piece.area <= 0:
        raise HTTPException(status_code=400, detail="Invalid polygon")

    tile_w, tile_h, joint = req.tile.width, req.tile.height, req.tile.joint
    step = req.step_scan_mm
    min_cut_threshold = tile_w * req.min_cut_ratio

    minx, miny, maxx, maxy = piece.bounds

    best = None  # (score, dx, dy, full, cut, min_cut, loss%)
    for dx in range(0, tile_w, step):
        for dy in range(0, tile_h, step):
            full, cut, min_cut = compute_calepinage(piece, tile_w, tile_h, joint, minx + dx, miny + dy)
            to_order = full + cut

            piece_area_m2 = piece.area / 1_000_000
            tile_area_m2 = (tile_w * tile_h) / 1_000_000
            ordered_area_m2 = to_order * tile_area_m2
            loss_percent = ((ordered_area_m2 - piece_area_m2) / piece_area_m2) * 100

            if req.mode == "economique":
                # objectif: minimiser carreaux à commander, puis minimiser coupés
                score = -(to_order * 1000 + cut)  # plus grand = meilleur
            else:
                # objectif: max min_cut, pénaliser < 1/3
                score = min_cut
                if min_cut < min_cut_threshold:
                    score -= 1000

                # option : plafonner la perte (ex 15%)
                if req.loss_cap_percent is not None and loss_percent > req.loss_cap_percent:
                    score -= 10_000

            if best is None or score > best[0]:
                best = (score, dx, dy, full, cut, min_cut, loss_percent)

    _, dx, dy, full, cut, min_cut, loss_percent = best
    to_order = full + cut
    piece_area_m2 = piece.area / 1_000_000
    tile_area_m2 = (tile_w * tile_h) / 1_000_000
    ordered_area_m2 = to_order * tile_area_m2

    return CalepinageResponse(
        mode=req.mode,
        origin_dx=dx,
        origin_dy=dy,
        full_count=full,
        cut_count=cut,
        tiles_to_order=to_order,
        piece_area_m2=round(piece_area_m2, 2),
        ordered_area_m2=round(ordered_area_m2, 2),
        loss_percent=round(loss_percent, 1),
        min_cut_mm=round(min_cut, 0),
    )
