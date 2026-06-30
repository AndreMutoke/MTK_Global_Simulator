import curses
import time
import math
import random
from sklearn.ensemble import RandomForestClassifier

# ===========================================================
# 1. MODÈLE MATHÉMATIQUE & IA (HAVERSINE + RANDOM FOREST)
# ===========================================================

def distance_haversine(lat1, lon1, lat2, lon2):
    """ Calcule la distance en km entre deux coordonnées GPS """
    R = 6371.0
    lat1_r, lon1_r, lat2_r, lon2_r = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = math.sin(dlat / 2)**2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

# Entraînement d'un mini-modèle Random Forest pour la console
X_train = []
y_train = []
for _ in range(1000):
    dist = random.uniform(0, 150)
    pin_valide = random.choice([0, 1])
    if not pin_valide:
        risque = 2 # Très élevé
    else:
        if dist <= 3.0: risque = 0    # Léger
        elif dist <= 15.0: risque = 1  # Doute
        else: risque = 2               # Très élevé
    X_train.append([dist, pin_valide])
    y_train.append(risque)

rf_modele = RandomForestClassifier(n_estimators=50, random_state=42)
rf_modele.fit(X_train, y_train)

# ===========================================================
# 2. CONFIGURATION ET CONSTANTES DE SIMULATION
# ===========================================================

LAT_MAISON, LON_MAISON = -11.6600, 27.4790
LAT_TRAVAIL, LON_TRAVAIL = -11.6650, 27.4850

STATS = {
    "total": 0,
    "favorables": 0,
    "defavorables": 0,
    "pos_bonne": 0,
    "pos_mauvaise": 0,
    "leger": 0,
    "doute": 0,
    "tres_eleve": 0,
    "mfa_declenches": 0,
    "mfa_reussis": 0
}

LOGS = []
def ajouter_log(message):
    """ Ajoute un message de log et garde les 15 derniers """
    LOGS.append(f"[{time.strftime('%H:%M:%S')}] {message}")
    if len(LOGS) > 15:
        LOGS.pop(0)

# ===========================================================
# 3. INTERFACE GRAPHIQUE CONSOLE (CURSES TUI)
# ===========================================================

def dessiner_boite(stdscr, y, x, h, w, titre=""):
    """ Dessine un cadre ASCII propre avec un titre """
    for i in range(y, y + h):
        for j in range(x, x + w):
            if i == y or i == y + h - 1:
                stdscr.addch(i, j, '-')
            elif j == x or j == x + w - 1:
                stdscr.addch(i, j, '|')
    
    stdscr.addch(y, x, '+')
    stdscr.addch(y, x + w - 1, '+')
    stdscr.addch(y + h - 1, x, '+')
    stdscr.addch(y + h - 1, x + w - 1, '+')
    
    if titre:
        stdscr.addstr(y, x + 2, f" {titre} ", curses.A_BOLD)

def executer_simulation_pas_a_pas():
    """ Simule 1 transaction (alternance favorable / défavorable) """
    if STATS["total"] >= 100:
        ajouter_log("Simulation terminée (100/100 transactions évaluées).")
        return

    id_tx = STATS["total"] + 1
    est_favorable = (id_tx % 2 != 0) # Alterner 50/50

    numero_dest = "243970000006"
    
    if est_favorable:
        STATS["favorables"] += 1
        pin = "1208"
        # 50% de chance d'être à la maison, 50% d'être trop loin
        si_proche = (random.choice([True, False]))
        if si_proche:
            lat = LAT_MAISON + random.uniform(-0.01, 0.01)
            lon = LON_MAISON + random.uniform(-0.01, 0.01)
        else:
            lat = -4.3220 # Kinshasa
            lon = 15.3160
    else:
        STATS["defavorables"] += 1
        pin = random.choice(["1111", "9999", "1208"])
        if pin == "1208":
            lat = -1.2921 # Nairobi (vol d'identité)
            lon = 36.8219
        else:
            lat = LAT_MAISON + random.uniform(-0.1, 0.1)
            lon = LON_MAISON + random.uniform(-0.1, 0.1)

    # Calcul distance
    dist_m = distance_haversine(lat, lon, LAT_MAISON, LON_MAISON)
    dist_t = distance_haversine(lat, lon, LAT_TRAVAIL, LON_TRAVAIL)
    dist_min = min(dist_m, dist_t)

    # Évaluation IA
    pin_ok = 1 if pin == "1208" else 0
    pred = rf_modele.predict([[dist_min, pin_ok]])[0]
    seuils = {0: "Léger", 1: "Doute", 2: "Très élevé"}
    decision = seuils[pred]

    # Stats géographiques pour les favorables
    pos_status = "NON CONFORME"
    if est_favorable:
        if dist_min <= 3.0:
            pos_status = "BONNE POSITION"
            STATS["pos_bonne"] += 1
        else:
            pos_status = "MAUVAISE POSITION"
            STATS["pos_mauvaise"] += 1

    # MAJ Statistiques de décision
    if decision == "Léger":
        STATS["leger"] += 1
        ajouter_log(f"TX #{id_tx:02d} [FAV] Dest: {numero_dest} | PIN: {pin} | {dist_min:.1f}km -> Décision: {decision.upper()} (Validée)")
    elif decision == "Doute":
        STATS["doute"] += 1
        STATS["mfa_declenches"] += 1
        # Simuler une réussite MFA à 80%
        mfa_ok = random.random() > 0.2
        if mfa_ok:
            STATS["mfa_reussis"] += 1
            ajouter_log(f"TX #{id_tx:02d} [WARN] MFA Déclenché -> CODE OTP VALIDE. Transaction approuvée.")
        else:
            ajouter_log(f"TX #{id_tx:02d} [WARN] MFA Déclenché -> ÉCHEC OTP. Transaction bloquée.")
    else:
        STATS["tres_eleve"] += 1
        ajouter_log(f"TX #{id_tx:02d} [REFUS] Dest: {numero_dest} | PIN: {pin} | {dist_min:.1f}km -> Décision: TRÈS ÉLEVÉ (Compte Verrouillé)")

    STATS["total"] += 1

def main_curses(stdscr):
    # Désactiver le curseur clignotant
    curses.curs_set(0)
    # Rendre stdscr.getch() non bloquant (rafraîchissement automatique)
    stdscr.nodelay(True)
    stdscr.timeout(300) # Rafraîchissement de l'écran toutes les 300ms

    # Initialisation des couleurs
    curses.start_color()
    curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
    curses.init_pair(2, curses.COLOR_YELLOW, curses.COLOR_BLACK)
    curses.init_pair(3, curses.COLOR_RED, curses.COLOR_BLACK)
    curses.init_pair(4, curses.COLOR_CYAN, curses.COLOR_BLACK)
    curses.init_pair(5, curses.COLOR_MAGENTA, curses.COLOR_BLACK)
    curses.init_pair(6, curses.COLOR_WHITE, curses.COLOR_BLUE)

    en_simulation_auto = False
    ajouter_log("Console Dashboard initialisé. Modèle Random Forest chargé.")
    ajouter_log("Prêt pour la simulation. Appuyez sur [S] pour lancer le flux.")

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()

        # Sécurité si le terminal est trop petit
        if h < 24 or w < 80:
            stdscr.addstr(0, 0, "Erreur : Terminal trop petit !", curses.color_pair(3))
            stdscr.addstr(1, 0, f"Requis: 80x24 minimum (Actuel: {w}x{h})", curses.A_BOLD)
            stdscr.addstr(2, 0, "Veuillez agrandir votre fenêtre de console.", curses.A_DIM)
            stdscr.refresh()
            time.sleep(0.5)
            continue

        # 1. EN-TÊTE PREMIUM
        stdscr.attron(curses.color_pair(6) | curses.A_BOLD)
        stdscr.addstr(0, 0, " " * w)
        titre_header = "MTK-SECURE — TABLEAU DE BORD DE SURVEILLANCE IA (RANDOM FOREST)"
        stdscr.addstr(0, (w - len(titre_header)) // 2, titre_header)
        stdscr.attroff(curses.color_pair(6) | curses.A_BOLD)

        # 2. BLOC GAUCHE : STATISTIQUES GLOBALEs (Largeur 38)
        dessiner_boite(stdscr, 2, 2, 13, 36, "STATISTIQUES DES FLUX")
        stdscr.addstr(4, 4, f"Total Transactions : {STATS['total']}/100", curses.A_BOLD)
        stdscr.addstr(5, 4, f" ├─ Cas Favorables : {STATS['favorables']}", curses.color_pair(4))
        stdscr.addstr(6, 4, f" │   ├─ Bonne Pos. : {STATS['pos_bonne']}", curses.color_pair(1))
        stdscr.addstr(7, 4, f" │   └─ Mauv. Pos. : {STATS['pos_mauvaise']}", curses.color_pair(2))
        stdscr.addstr(8, 4, f" └─ Cas Hostiles   : {STATS['defavorables']}", curses.color_pair(3))
        
        # 3. BLOC GAUCHE BAS : ÉVALUATIONS IA
        dessiner_boite(stdscr, 15, 2, 9, 36, "CLASSIFICATIONS IA")
        stdscr.addstr(17, 4, "Risque LÉGER    :", curses.color_pair(1))
        stdscr.addstr(17, 22, f"{STATS['leger']} txs", curses.A_BOLD)
        stdscr.addstr(18, 4, "Risque DOUTE    :", curses.color_pair(2))
        stdscr.addstr(18, 22, f"{STATS['doute']} txs", curses.A_BOLD)
        stdscr.addstr(19, 4, "Risque ÉLEVÉ/CRIT:", curses.color_pair(3))
        stdscr.addstr(19, 22, f"{STATS['tres_eleve']} txs", curses.A_BOLD)
        stdscr.addstr(21, 4, "Succès MFA OTP  :", curses.color_pair(5))
        stdscr.addstr(21, 22, f"{STATS['mfa_reussis']}/{STATS['mfa_declenches']}", curses.A_BOLD)

        # 4. BLOC DROIT : LIVE LOGS (Prend tout l'espace disponible à droite)
        largeur_droite = w - 41
        dessiner_boite(stdscr, 2, 39, 22, largeur_droite, "FLUX D'ÉVÉNEMENTS TEMPS RÉEL (RANDOM FOREST)")
        
        # Affichage des logs inversés (les plus récents en bas)
        y_log_start = 4
        for i, log in enumerate(LOGS):
            if y_log_start + i < 23:
                # Coloration intelligente des lignes de log
                color = curses.color_pair(4) # Cyan par défaut
                if "[REFUS]" in log or "bloquée" in log:
                    color = curses.color_pair(3) | curses.A_BOLD
                elif "approuvée" in log or "[SUCCÈS]" in log or "LÉGER" in log:
                    color = curses.color_pair(1)
                elif "[WARN]" in log:
                    color = curses.color_pair(2) | curses.A_BOLD

                # Tronquer si trop large
                ligne_tronquee = log[:largeur_droite - 4]
                stdscr.addstr(y_log_start + i, 41, ligne_tronquee, color)

        # 5. PIED DE PAGE ET CONFIGURATION DES TOUCHES
        statut_sim = "ACTIVE" if en_simulation_auto else "EN PAUSE"
        color_statut = curses.color_pair(1) if en_simulation_auto else curses.color_pair(2)
        
        stdscr.addstr(24, 2, "Contrôles clavier : ", curses.A_DIM)
        stdscr.addstr("[S] ", curses.A_BOLD)
        stdscr.addstr("Simuler Auto  |  ")
        stdscr.addstr("[E] ", curses.A_BOLD)
        stdscr.addstr("Une étape  |  ")
        stdscr.addstr("[R] ", curses.A_BOLD)
        stdscr.addstr("Reset stats  |  ")
        stdscr.addstr("[Q] ", curses.A_BOLD)
        stdscr.addstr("Quitter")

        stdscr.addstr(24, w - 25, "Statut Sim: ")
        stdscr.addstr(statut_sim, color_statut | curses.A_BOLD)

        # Gestion de la simulation automatique pas à pas à chaque tick d'horloge
        if en_simulation_auto and STATS["total"] < 100:
            executer_simulation_pas_a_pas()
            time.sleep(0.3) # Ralentir la simulation pour qu'elle soit lisible visuellement
        elif STATS["total"] >= 100 and en_simulation_auto:
            en_simulation_auto = False

        stdscr.refresh()

        # Capture non bloquante des entrées clavier
        try:
            touche = stdscr.getch()
        except Exception:
            touche = -1

        if touche == ord('q') or touche == ord('Q'):
            break
        elif touche == ord('s') or touche == ord('S'):
            en_simulation_auto = not en_simulation_auto
            ajouter_log(f"Simulation auto : {'Démarrée' if en_simulation_auto else 'Arrêtée'}")
        elif touche == ord('e') or touche == ord('E'):
            executer_simulation_pas_a_pas()
        elif touche == ord('r') or touche == ord('R'):
            STATS.update({k: 0 for k in STATS})
            LOGS.clear()
            en_simulation_auto = False
            ajouter_log("Réinitialisation des compteurs et de l'historique effectuée.")

if __name__ == "__main__":
    # Exécution de l'application curses sécurisée par le wrapper standard
    curses.wrapper(main_curses)
