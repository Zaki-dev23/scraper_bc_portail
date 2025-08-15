import sys
import os
import uuid
import json
import time
import re
from datetime import datetime
import pandas as pd
from multiprocessing import Pool

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

# Import de ton service SDM (ajuste selon ton projet)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from services.sdm_service import SDMService


def flatten_secteurs(secteurs):
    """Aplatir récursivement la hiérarchie secteurs avec enfants"""
    flat = []
    for secteur in secteurs:
        if "label" in secteur and "id" in secteur:
            flat.append({"id": secteur["id"], "label": secteur["label"]})
        if "children" in secteur and secteur["children"]:
            flat.extend(flatten_secteurs(secteur["children"]))
    return flat


def get_total_pages(driver, url):
    driver.get(url)
    try:
        pagination = WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.CLASS_NAME, "pagination")))
        pages = [int(link.text) for link in pagination.find_elements(By.TAG_NAME, "a") if link.text.strip().isdigit()]
        return max(pages) if pages else 1
    except:
        return 1


def extract_additional_info(driver):
    info = {
        "nature_de_prestation": "",
        "articles": []
    }
    try:
        nature_span = driver.find_element(By.XPATH, "//i[contains(@class, 'fa-screwdriver-wrench')]/ancestor::span/following-sibling::div//span[2]")
        info["nature_de_prestation"] = nature_span.text.strip()
    except Exception as e:
        print(f"⚠️ Nature de prestation non trouvée: {e}")

    try:
        expand_all_btn = driver.find_element(By.XPATH, "//button[contains(text(), 'Tout afficher')]")
        driver.execute_script("arguments[0].click();", expand_all_btn)
        print("✅ Cliqué sur 'Tout afficher'")
        time.sleep(2)

        container = driver.find_element(By.ID, "accordionPanelsStayOpenExample")
        articles = container.find_elements(By.CLASS_NAME, "accordion-item")

        for idx, article in enumerate(articles, start=1):
            try:
                heading = driver.find_element(By.ID, f"article-{idx}-heading")
                button = heading.find_element(By.TAG_NAME, "button")
                spans = button.find_elements(By.TAG_NAME, "span")
                if spans:
                    span_text = spans[0].text
                    title = button.text.replace(span_text, "").strip()
                else:
                    title = button.text.strip()

                panel = driver.find_element(By.ID, f"article-{idx}-panel")

                caracteristiques = ""
                try:
                    caracteristiques_span = panel.find_element(By.CSS_SELECTOR, "span.text-black")
                    caracteristiques = caracteristiques_span.text.strip()
                except Exception as e:
                    print(f"⚠️ Caractéristiques non trouvées pour article {idx}: {e}")

                unite = quantite = garantie = tva = ""
                try:
                    sub_cards = panel.find_elements(By.CSS_SELECTOR, "div.content__article--subMiniCard")
                    labels = panel.find_elements(By.CSS_SELECTOR, "div.content__article__miniCard span")

                    for i, label in enumerate(labels):
                        label_text = label.text.strip().lower()
                        if i < len(sub_cards):
                            value = sub_cards[i].text.strip()
                            if "unité" in label_text or "mesure" in label_text:
                                unite = value
                            elif "quantité" in label_text:
                                quantite = value
                            elif "tva" in label_text:
                                tva = value
                            elif "garantie" in label_text:
                                garantie = value

                except Exception as e:
                    print(f"⚠️ Erreur extraction unité/quantité/garantie pour article {idx}: {e}")

                article_info = {
                    "id": idx,
                    "title": title,
                    "caracteristiques": caracteristiques,
                    "unite": unite,
                    "quantite": quantite,
                    # "tva": tva,
                    "garantie": garantie
                }

                info["articles"].append(article_info)

            except Exception as e:
                print(f"⚠️ Erreur extraction article {idx}: {e}")
                continue
    except Exception as e:
        print(f"⚠️ Pas d'articles trouvés: {e}")

    return info


def extract_cards(driver, sdm_service):
    cards = driver.find_elements(By.CLASS_NAME, "entreprise__card")
    results = []

    for card in cards:
        ref = objet = acheteur = date_limite = lieu_execution = lien_soumission = ""
        links = card.find_elements(By.TAG_NAME, "a")

        for link in links:
            text = link.text.strip()
            href = link.get_attribute("href")

            if "Référence" in text:
                ref = text.replace("Référence :", "").strip()
                lien_soumission = "https://www.marchespublics.gov.ma" + href if href.startswith("/") else href
            elif "Objet" in text:
                objet = text.replace("Objet :", "").strip()
            elif "Acheteur" in text:
                acheteur = text.replace("Acheteur :", "").strip()
            elif "Date limite" in text:
                lines = text.split("\n")
                try:
                    date_obj = datetime.strptime(f"{lines[1]} {lines[2]}", "%d/%m/%Y %H:%M")
                    date_limite = date_obj.strftime("%Y-%m-%d %H:%M:%S")
                except:
                    pass
                if "Lieu d'exécution" in lines:
                    idx = lines.index("Lieu d'exécution")
                    if idx + 1 < len(lines):
                        lieu_execution = lines[idx + 1].strip()

        ville_id = get_ville_id_label(lieu_execution, sdm_service)

        if ref:
            row = {
                "Référence": ref,
                "Objet": objet,
                "Acheteur": acheteur,
                "Date_limite": date_limite,
                "Lieu_execution": lieu_execution,
                "lien_soumission": lien_soumission,
                "reserve_pme": "0",
                "villes[]": ville_id,
                "ville_id": lieu_execution  # Ajout de l'id ville ici
            }

            if lien_soumission:
                try:
                    driver.execute_script("window.open(arguments[0]);", lien_soumission)
                    driver.switch_to.window(driver.window_handles[-1])
                    time.sleep(2)

                    # puis appeler la méthode de téléchargement :
                    zip_path = selenium_download_first_zip(driver)
                    if zip_path:
                        print(f"📁 Fichier téléchargé : {zip_path}")
                        row["fichier_path"] = zip_path  # <-- Ajouter ici
                    else:
                        print("❌ Aucun ZIP téléchargé.")

                    details = extract_additional_info(driver)
                    row.update(details)

                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])
                except Exception as e:
                    print(f"❌ Erreur lors récupération page soumission : {e}")

            results.append(row)
    return results



def wait_for_download_completion(folder_path, timeout=30):
    """
    Attend qu'un nouveau fichier apparaisse dans le dossier, puis que le fichier .crdownload disparaisse.
    """
    seconds = 0
    before = set(os.listdir(folder_path))
    while seconds < timeout:
        time.sleep(1)
        after = set(os.listdir(folder_path))
        new_files = after - before
        if new_files:
            # Il y a au moins un nouveau fichier, vérifier qu'il n'y a pas de fichiers temporaires
            downloading = [f for f in new_files if f.endswith('.crdownload')]
            if not downloading:
                # Aucun fichier en cours de téléchargement
                # On retourne le premier fichier trouvé (supposé être le zip)
                return os.path.join(folder_path, new_files.pop())
        seconds += 1
    return None  # timeout

def selenium_download_first_zip(driver):

    unique_id = uuid.uuid4().hex[:12]
    target_folder = os.path.abspath(os.path.join("bc-files", unique_id))
    os.makedirs(target_folder, exist_ok=True)

    driver.execute_cdp_cmd("Page.setDownloadBehavior", {
        "behavior": "allow",
        "downloadPath": target_folder
    })

    try:
        time.sleep(3)
        try:
            file_block = driver.find_element(By.ID, "file")
            parent_div = file_block.find_element(By.XPATH, "..")
            grand_parent = parent_div.find_element(By.XPATH, "..")
            link_element = grand_parent.find_element(By.TAG_NAME, "a")

            href = link_element.get_attribute("href")
            if href.startswith("/"):
                href = "https://www.marchespublics.gov.ma" + href

            print(f"✅ Lien ZIP trouvé : {href}")

            # Préparer le dossier avant téléchargement
            before_files = set(os.listdir(target_folder))

            driver.execute_script("arguments[0].scrollIntoView(true);", link_element)
            time.sleep(1)
            driver.execute_script("arguments[0].click();", link_element)

            # Attendre que le fichier soit téléchargé
            zip_path = wait_for_download_completion(target_folder, timeout=30)
            if zip_path and os.path.exists(zip_path):
                print(f"✅ Téléchargement réussi : {zip_path}")
                return zip_path
            else:
                print("❌ Le fichier ZIP n’a pas été trouvé après le téléchargement.")
                print(f"📂 Contenu final du dossier : {os.listdir(target_folder)}")
                return None

        except Exception as e:
            print(f"❌ Impossible de trouver ou cliquer sur le lien ZIP : {e}")
            return None

    except Exception as e:
        print(f"❌ Erreur lors du téléchargement ZIP : {e}")
        return None
    
# get ville_id_label    
def get_ville_id_label(lien_execution, sdmService):
    if not lien_execution:
        return None
    if lien_execution.upper().startswith("MAROC"):
        print("✅ Commence par MAROC")
        parts = lien_execution.split(",")
        if len(parts) > 1:
            ville_nom = parts[1].strip()
        else:
            ville_nom = lien_execution
        print(f"🔍 Recherche ID ville pour : {ville_nom}")
        ville_id = sdmService.get_ville_id_by_nom(ville_nom.upper())
        print(f"✅ ID ville trouvé : {ville_id}")
        return ville_id
    else:
        ville_id = sdmService.get_ville_id_by_nom(lien_execution.upper().strip())
        print(f"🔍 Recherche ID ville pour : {lien_execution.upper().strip()}")
        return ville_id

def format_bc_data(consultation, secteur_id):
    bc_data = {
        "secteurs_activite_bc_id": str(secteur_id),
        "reference": consultation["Référence"],
        "acheteur": consultation["Acheteur"],
        "objet": consultation["Objet"],
        "date_limite": consultation["Date_limite"][:16],  # format 'YYYY-MM-DDTHH:MM'
        "reserve_pme": consultation.get("reserve_pme", "0"),
        "lien_soumission": consultation["lien_soumission"],
        "villes[]": str(consultation["villes[]"])
    }

    # Ajouter les articles avec index
    for i, article in enumerate(consultation.get("articles", [])):
        bc_data[f"articles[{i}][titre]"] = article.get("title", "")
        bc_data[f"articles[{i}][caracteristique]"] = article.get("caracteristiques", "")
        bc_data[f"articles[{i}][quantite]"] = article.get("quantite", "")
        bc_data[f"articles[{i}][unite]"] = article.get("unite", "")
        bc_data[f"articles[{i}][garantie]"] = article.get("garantie", "")

    return bc_data

    

def main():
    sdm_service = SDMService(os.getenv("LOGIN_SDM"), os.getenv("PASSWORD_SDM"))
    if not sdm_service.login():
        print("❌ Échec connexion à SDM")
        return
    print("✅ Connecté à l'API SDM")

    # Configuration Selenium
    options = Options()
    options.add_argument("--start-maximized")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    wait = WebDriverWait(driver, 10)

    # Accéder à la page consultation
    driver.get("https://www.marchespublics.gov.ma/bdc/entreprise/consultation/")
    time.sleep(2)

    # Ouvrir filtre
    btn_filter = wait.until(EC.element_to_be_clickable((By.CLASS_NAME, "content-icon__settings")))
    driver.execute_script("arguments[0].click();", btn_filter)
    time.sleep(1)

    # Récupérer sous-catégories du site
    select_element = wait.until(EC.presence_of_element_located((By.ID, "search_consultation_entreprise_naturePrestation")))
    select = Select(select_element)
    sous_categories = [{"value": opt.get_attribute("value"), "text": opt.text.strip().replace("’", "'")}
                       for opt in select.options[1:]]

    # Récupérer secteurs depuis la base SDM
    secteurs_db = sdm_service.get_secteurs_bc()
    secteurs_flat = flatten_secteurs(secteurs_db)

    # Préparer mapping label -> id (normalisation)
    secteurs_label_to_id = {
        s["label"].lower().replace("’", "'"): s["id"] for s in secteurs_flat
    }
    print("📊 Liste des secteurs depuis la base SDM :\n")
    for label, secteur_id in secteurs_label_to_id.items():
        print(f"🔹 {label} ➝ ID: {secteur_id}")


    db_labels_lower = list(secteurs_label_to_id.keys())

    # Comparer sous-catégories extraites avec base SDM
    comparison_results = []

    for item in sous_categories:
        label_norm = item["text"].lower().replace("’", "'")
        found = 1 if label_norm in secteurs_label_to_id else 0
        secteur_id = secteurs_label_to_id.get(label_norm) if found else None

        comparison_results.append({
            "value": item["value"],
            "text": item["text"],
            "text_bool": str(found),
            "secteur_id": secteur_id
        })

    print("\n✅ Résultat comparaison sous-catégories avec la base :")
    print(json.dumps(comparison_results, indent=2, ensure_ascii=False))

    driver.quit()

    today = datetime.today().strftime("%Y-%m-%d")

    # Extraction des consultations pour sous-catégories valides
    options = Options()
    options.add_argument("--start-maximized")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

    output = {}

    valid_subcats = [item for item in comparison_results if item["text_bool"] == "1"]

    for subcat in valid_subcats:
        nature_value = subcat["value"]
        nature_label = subcat["text"]
        secteur_ids = subcat["secteur_id"]
        output[nature_label] = []

        base_url = (
            f"https://www.marchespublics.gov.ma/bdc/entreprise/consultation/"
            f"?search_consultation_entreprise%5BnaturePrestation%5D={nature_value}"
            f"&search_consultation_entreprise%5BpageSize%5D=50"
            f"&search_consultation_entreprise%5BdateMiseEnLigneStart%5D={today}"
            f"&search_consultation_entreprise%5BdateMiseEnLigneEnd%5D={today}"
        )

        total_pages = get_total_pages(driver, base_url)
        print(f"\n▶ Extraction: '{secteur_ids}' '{nature_label}' ({nature_value}) - {total_pages} page(s)")

        for page in range(1, total_pages + 1):
            url = f"{base_url}&page={page}"
            driver.get(url)
            time.sleep(1.5)
            data = extract_cards(driver, sdm_service)
            if data:
                print("\n✅ Extraction terminée, traitement des données...")
                for idx, consultation in enumerate(data):
                    print(f"🔁 Traitement consultation {idx + 1}/{len(data)}")
                    bc_data = format_bc_data(consultation, secteur_ids)
                    print("📦 Données BC générées :")
                    # print(json.dumps(bc_data, indent=2, ensure_ascii=False))

                    # Ici tu peux ensuite appeler SDM :
                    file_path = consultation.get("fichier_path")
                    print(f"📁 Fichier local : {file_path}")
                    if bc_data and file_path and os.path.exists(file_path):
                        result = sdm_service.create_bon_commande(bc_data, file_path)
                    elif bc_data and not file_path:
                        result = sdm_service.create_bon_commande(bc_data)
                    else:
                        print(f"❌ Données incomplètes : bc_data={bool(bc_data)}, fichier={file_path}")
                        

    driver.quit()


if __name__ == "__main__":
    main()
