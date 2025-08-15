from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime, timedelta
import time


def init_driver(headless=True):
    """Initialise et retourne un driver Chrome."""
    options = Options()
    if headless:
        options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)


def build_base_url(days_back=7):
    """Construit l'URL de recherche avec les dates."""
    today = datetime.today()
    start_date = (today - timedelta(days=days_back)).strftime("%Y-%m-%d")
    end_date = today.strftime("%Y-%m-%d")

    return (
        "https://www.marchespublics.gov.ma/bdc/entreprise/consultation/resultat?"
        f"search_consultation_resultats%5BdateMiseEnLigneStart%5D={start_date}"
        f"&search_consultation_resultats%5BdateMiseEnLigneEnd%5D={end_date}"
        "&search_consultation_resultats%5BpageSize%5D=50"
    )


def parse_card(card):
    """Analyse une carte et retourne un dictionnaire."""
    try:
        ref = card.find_element(By.XPATH, ".//div[contains(text(), 'Référence :')]").text.strip().replace("Référence : ", "")
        objet = card.find_element(By.XPATH, ".//div[contains(@class, 'truncate_fullWidth') and .//span[contains(text(), 'Objet')]]").text.replace("Objet : ", "").strip()
        acheteur = card.find_element(By.XPATH, ".//div[contains(@class, 'table__links') and .//span[contains(text(), 'Acheteur')]]").text.replace("Acheteur :", "").strip()
        date_pub = card.find_element(By.XPATH, ".//div[span[contains(text(), 'Date de publication du résultat')]]").text.split(":")[-1].strip()
        devis = card.find_element(By.XPATH, ".//span[contains(text(), 'Nombre de devis reçus')]//span").text.strip()

        try:
            entreprise = card.find_element(By.XPATH, ".//span[contains(text(), 'Entreprise attributaire')]//span").text.strip()
            montant = card.find_element(By.XPATH, ".//span[contains(text(), 'Montant TTC')]//span").text.strip()
            return {
                "Référence": ref,
                "Objet": objet,
                "Acheteur": acheteur,
                "Date publication": date_pub,
                "Nombre devis": devis,
                "Entreprise attributaire": entreprise,
                "Montant TTC": montant
            }
        except:
            return {
                "Référence": ref,
                "Objet": objet,
                "Acheteur": acheteur,
                "Date publication": date_pub,
                "Nombre devis": devis,
                "Avis": "Avis d'achat infructueux"
            }

    except Exception as e:
        print("❌ Erreur lors de l’analyse d’une carte :", e)
        return None


def scrape_results(driver, base_url):
    """Scrape toutes les pages et retourne la liste des résultats."""
    results = []
    page = 1

    while True:
        url = f"{base_url}&page={page}"
        print(f"\n📄 Chargement de la page {page} : {url}")
        driver.get(url)
        time.sleep(4)

        cards = driver.find_elements(By.CLASS_NAME, "entreprise__card")
        print(f"✅ {len(cards)} résultats trouvés sur page {page}")

        if not cards:
            break

        for card in cards:
            data = parse_card(card)
            if data:
                results.append(data)

        try:
            driver.find_element(By.XPATH, "//ul[@class='pagination']//a[@rel='next']")
            page += 1
        except NoSuchElementException:
            break

    return results


def display_results(results):
    """Affiche les résultats en console."""
    for i, r in enumerate(results, start=1):
        print(f"\n──────────────────────────────────── Résultat {i}────────────────────────────────────")
        for k, v in r.items():
            print(f"{k} : {v}")
        print("────────────────────────────────────────────────────────────────────────────────────────")
    print(f"\n✅ Total : {len(results)} résultats extraits.\n")


def main():
    driver = init_driver(headless=True)
    try:
        base_url = build_base_url(days_back=7)
        results = scrape_results(driver, base_url)
        display_results(results)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
