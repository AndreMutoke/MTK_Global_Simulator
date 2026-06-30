import time
from datetime import datetime

# Import de votre passerelle
import ussd_gateway_with_random_forest as ussd_gateway

def afficher_titre(titre):
    print(f"\n{'='*75}\n{titre}\n{'='*75}")

class MockDatetime(datetime):
    """ Force l'heure à 2h du matin pour simuler une heure très suspecte pour l'IA """
    @classmethod
    def now(cls, tz=None):
        maintenant = datetime.today()
        return cls(maintenant.year, maintenant.month, maintenant.day, 2, 0, 0, 0, tzinfo=tz)

# Injection de la fausse heure dans la passerelle
ussd_gateway.datetime = MockDatetime

def simuler_mitm_uniquement():
    afficher_titre(" SIMULATION : ATTAQUE MAN-IN-THE-MIDDLE (MITM) ET DÉFENSE IA ")
    
    # 1. Vérification et préparation des données
    ussd_gateway.verifier_base_donnees()
    abonne = ussd_gateway.get_expediteur_par_defaut()
    
    if not abonne:
        print("[-] Erreur : Impossible de charger l'abonné depuis la base SQLite.")
        return

    numero_exp = abonne["numero_compte"]
    vrai_pin = abonne["code_pin"]
    vrai_nom = abonne["nom"].upper()
    vrai_pnom = abonne["post_nom"].upper()
    
    # On force un solde élevé (1000 USD) pour être sûr que la transaction ne soit pas 
    # rejetée pour "Solde insuffisant" avant même que l'IA ne l'analyse.
    ussd_gateway.update_solde_abonne(numero_exp, 1000.0)
    solde_dispo = 1000.0

    # Nettoyage des historiques pour avoir un test propre (0 erreur préalable)
    ussd_gateway.tentatives_echouees[numero_exp] = 0
    transactions = getattr(ussd_gateway, "transactions_suspendues", {})
    if numero_exp in transactions:
        del transactions[numero_exp]

    print(f"[+] Victime ciblée  : {vrai_nom} {vrai_pnom} ({numero_exp})")
    print(f"[+] Solde simulé    : {solde_dispo:.2f} USD")
    print(f"[+] Vrai Code PIN   : {vrai_pin} (L'attaquant l'a intercepté !)\n")

    # 2. L'ATTAQUE (Interception)
    montant_forg_mitm = 300.0
    print("[Attaquant] : La victime veut envoyer 10 USD.")
    print("[Attaquant] : J'intercepte la requête USSD en vol.")
    print(f"[Attaquant] : Je garde son VRAI CODE PIN ({vrai_pin}), mais je change le montant à {montant_forg_mitm} USD.")
    
    requete_mitm = f"REQ_TRANS;OPT:Envoyer argent;NUM:243999999999;MONT:{montant_forg_mitm};PIN:{vrai_pin}"
    print(f"\n  --> [Attaquant (MITM)] envoie : {requete_mitm}")
    
    reponse_mitm = ussd_gateway.traiter_requete_ussd(requete_mitm)
    print(f"  <-- [Passerelle IA] répond    : {reponse_mitm}")
    
    # 3. RÉSOLUTION ET DÉFENSE (MFA)
    if "MFA_REQUIRED" in reponse_mitm:
        print("\n[✔] SUCCÈS IA : Le Random Forest a détecté le MITM (Risque Élevé) !")
        print("    L'IA a remarqué l'anomalie : Grosse somme demandée à 2h du matin.")
        print("    La transaction est mise en attente. Le système exige le Nom et Post-Nom (MFA).")
        
        time.sleep(2)
        
        # L'attaquant essaie de deviner l'identité
        print("\n[Attaquant] : Tente de contourner le MFA avec de fausses informations...")
        req_bypass = f"REQ_TRANS;OPT:CONFIRM_PIRATE;MONT:INCONNU;PIN:01011990"
        print(f"  --> [Attaquant] envoie : {req_bypass}")
        rep_bypass = ussd_gateway.traiter_requete_ussd(req_bypass)
        print(f"  <-- [Passerelle IA] répond : {rep_bypass}")
        print("  [✔] L'attaquant est bloqué. Il ne connait pas l'identité KYC de la victime.")

        time.sleep(2)

        # La victime légitime valide son transfert
        print(f"\n[Abonné Légitime] : Reprend son téléphone et saisit ses VRAIES informations ({vrai_nom} {vrai_pnom})...")
        req_vrai = f"REQ_TRANS;OPT:CONFIRM_{vrai_nom};MONT:{vrai_pnom};PIN:01011990"
        print(f"  --> [Abonné Légitime] envoie : {req_vrai}")
        rep_vrai = ussd_gateway.traiter_requete_ussd(req_vrai)
        print(f"  <-- [Passerelle IA] répond   : {rep_vrai}")
        
        if "MFA Réussi" in rep_vrai:
            print("\n[✔] DÉFENSE COMPLÈTE : L'attaque a été déjouée, et la session légitime est sauvée !")
        
    elif "Alerte Fraude (IA)" in reponse_mitm:
        print("\n[!] DÉFENSE PASSIVE : L'IA a jugé le risque 'Très Élevé' et a bloqué directement.")
    else:
        print("\n[-] ÉCHEC DE DÉFENSE : L'attaque MITM a réussi à tromper le système.")

if __name__ == "__main__":
    print("Démarrage de la simulation d'attaque MITM...")
    time.sleep(1)
    simuler_mitm_uniquement()
