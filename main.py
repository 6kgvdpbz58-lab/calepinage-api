from shapely.geometry import Polygon, box
import matplotlib.pyplot as plt

# =============================
# PARAMÈTRES UTILISATEUR
# =============================
MODE = "economique"  # "economique" ou "esthetique"

# =============================
# PIÈCE
# =============================
piece_points = [
    (0, 0),
    (5200, 0),
    (5200, 1800),
    (3000, 1800),
    (3000, 3800),
    (0, 3800)
]
piece = Polygon(piece_points)

# =============================
# CARRELAGE
# =============================
tile_width = 600
tile_height = 600
joint = 3

step_x = tile_width + joint
step_y = tile_height + joint

MIN_CUT = tile_width / 3  # règle métier esthétique

# =============================
# FONCTION CALEPINAGE
# =============================
def calepinage(x_start, y_start):
    full_tiles = []
    cut_tiles = []
    cut_sizes = []

    minx, miny, maxx, maxy = piece.bounds

    # ✅ MARGE : on démarre avant la pièce et on finit après
    start_x = x_start - (tile_width + joint) * 2
    start_y = y_start - (tile_height + joint) * 2
    end_x = maxx + (tile_width + joint) * 2
    end_y = maxy + (tile_height + joint) * 2

    y = start_y
    while y < end_y:
        x = start_x
        while x < end_x:
            tile = box(x, y, x + tile_width, y + tile_height)

            if piece.contains(tile):
                full_tiles.append(tile)

            elif piece.intersects(tile):
                inter = piece.intersection(tile)
                if not inter.is_empty:
                    cut_tiles.append(tile)

                    # approx taille mini de coupe
                    minx_i, miny_i, maxx_i, maxy_i = inter.bounds
                    cut_w = maxx_i - minx_i
                    cut_h = maxy_i - miny_i
                    cut_sizes.append(min(cut_w, cut_h))

            x += step_x
        y += step_y

    min_cut = min(cut_sizes) if cut_sizes else tile_width
    return full_tiles, cut_tiles, min_cut


# =============================
# CHOIX DU MEILLEUR CALAGE
# =============================
minx, miny, maxx, maxy = piece.bounds

best_full = None
best_cut = None
best_min_cut = 0
best_origin = (0, 0)

if MODE == "economique":
    # Objectif économique : MINIMISER le nombre de carreaux consommés (entiers + coupés)
    best_used = 10**9
    best_cut_count = 10**9

    for dx in range(0, tile_width, 50):
        for dy in range(0, tile_height, 50):
            full, cut, min_cut = calepinage(minx + dx, miny + dy)
            used = len(full) + len(cut)

            # tri économique : moins de carreaux consommés, puis moins de coupés
            if (used < best_used) or (used == best_used and len(cut) < best_cut_count):
                best_used = used
                best_cut_count = len(cut)
                best_full, best_cut, best_min_cut = full, cut, min_cut
                best_origin = (dx, dy)

else:
    # Objectif esthétique : MAXIMISER la plus petite coupe, pénaliser < 1/3
    best_score = -10**18

    for dx in range(0, tile_width, 50):
        for dy in range(0, tile_height, 50):
            full, cut, min_cut = calepinage(minx + dx, miny + dy)

            score = min_cut
            if min_cut < MIN_CUT:
                score -= 1000  # pénalité

            if score > best_score:
                best_score = score
                best_full, best_cut, best_min_cut = full, cut, min_cut
                best_origin = (dx, dy)

print(f"Mode : {MODE}")
print(f"Décalage retenu : X={best_origin[0]} mm / Y={best_origin[1]} mm")
print(f"Carreaux entiers : {len(best_full)}")
print(f"Carreaux coupés  : {len(best_cut)}")
print(f"Plus petite coupe: {round(best_min_cut)} mm (seuil 1/3 = {round(MIN_CUT)} mm)")

# =============================
# CALCULS MÉTIER (PERTE)
# =============================
surface_piece_m2 = piece.area / 1_000_000
surface_carreau_m2 = (tile_width * tile_height) / 1_000_000

carreaux_a_commander = len(best_full) + len(best_cut)
surface_commandee_m2 = carreaux_a_commander * surface_carreau_m2

perte_m2 = surface_commandee_m2 - surface_piece_m2
perte_pourcent = (perte_m2 / surface_piece_m2) * 100

print("\n--- RÉCAP CHANTIER ---")
print(f"Surface pièce           : {surface_piece_m2:.2f} m²")
print(f"Carreaux à commander    : {carreaux_a_commander}")
print(f"Surface commandée       : {surface_commandee_m2:.2f} m²")
print(f"Perte estimée           : {perte_pourcent:.1f} %")

# =============================
# AFFICHAGE
# =============================
plt.figure(figsize=(8, 6))
px, py = piece.exterior.xy
plt.plot(px, py, color="black", linewidth=2)
plt.fill(px, py, alpha=0.12)

# entiers
for t in best_full:
    tx, ty = t.exterior.xy
    plt.fill(tx, ty, alpha=0.6)

# coupés (superposés, mais OK pour visu)
for t in best_cut:
    tx, ty = t.exterior.xy
    plt.fill(tx, ty, alpha=0.35)

plt.title(f"Calepinage - {MODE}")
plt.axis("equal")
plt.grid(True)
plt.show()
