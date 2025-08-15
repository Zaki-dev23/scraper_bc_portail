from bc_scraper import main as bc_scraper_main
from resultat_bc_scraper import main as resultat_bc_scraper_main
from datetime import datetime


def main():
    print(f"=== Lancement du scraper des BC le {datetime.now().strftime('%Y-%m-%d')} ===")
    bc_scraper_main()

    print(f"=== Lancement du scraper des résultats BC le {datetime.now().strftime('%Y-%m-%d')} ===")
    resultat_bc_scraper_main()

if __name__ == "__main__":
    main()
