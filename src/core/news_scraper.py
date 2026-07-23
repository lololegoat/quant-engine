"""
Module: Scraper asynchrone hybride (Playwright & BeautifulSoup) - Version Résiliente.
Auteur: Quant-CTO-Architect
Description: Permet de scraper dynamiquement des portails d'actualités financiers.
             Intègre un contournement de consentement de base et une cible plus robuste.
"""

import asyncio
from typing import Any

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from src.utils.logger_config import setup_global_logging

# Initialisation du logger central
logger = setup_global_logging()


class FinancialNewsScraper:
    """
    Scraper asynchrone combinant Playwright pour le rendu JS et BeautifulSoup pour le parsing HTML rapide.
    """

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

    async def get_page_html(self, url: str) -> str:
        """
        Ouvre un navigateur asynchrone, charge la page de manière robuste.
        """
        logger.info(f"Ouverture de la session de navigation asynchrone pour : {url}")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)

            # On configure des cookies et un langage standard pour éviter certaines redirections de consentement
            context = await browser.new_context(
                user_agent=self.user_agent,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                timezone_id="America/New_York",
            )

            page = await context.new_page()

            try:
                # On attend simplement que le document HTML de base soit chargé (domcontentloaded)
                response = await page.goto(
                    url, timeout=30000, wait_until="domcontentloaded"
                )
                if not response or response.status >= 400:
                    status_code = response.status if response else "Unknown"
                    logger.error(
                        f"Impossible de charger la page. Statut HTTP : {status_code}"
                    )
                    return ""

                # Petite pause de stabilisation du rendu JS (1.5 seconde) au lieu d'un wait_for_selector strict
                await asyncio.sleep(1.5)

                html_content = await page.content()
                logger.info(
                    f"Rendu HTML extrait avec succès ({len(html_content)} caractères)."
                )
                return html_content

            except Exception as e:
                logger.error(
                    f"Erreur Playwright lors du chargement de l'URL {url} : {e!s}"
                )
                return ""
            finally:
                await context.close()
                await browser.close()

    def parse_news_titles(self, html_content: str) -> list[dict[str, Any]]:
        """
        Analyse le HTML et extrait les balises de titres d'actualités pertinents.
        """
        if not html_content:
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        articles_extracted: list[dict[str, Any]] = []

        # Ciblage des structures d'en-têtes et liens
        for index, item in enumerate(soup.find_all(["h1", "h2", "h3"])):
            title_text = item.get_text(strip=True)
            link_tag = item.find("a") or item.find_parent("a")
            link_url = (
                link_tag["href"] if link_tag and link_tag.has_attr("href") else None
            )

            # On filtre pour garder des titres éditoriaux significatifs
            if len(title_text) > 20 and not title_text.lower().startswith("consent"):
                articles_extracted.append(
                    {
                        "id": len(articles_extracted),
                        "title": title_text,
                        "link": link_url,
                    }
                )

        logger.info(
            f"Parsing terminé. {len(articles_extracted)} éléments potentiels extraits."
        )
        return articles_extracted


if __name__ == "__main__":

    async def main():
        scraper = FinancialNewsScraper(headless=True)

        # Test sur GlobeNewswire (un portail de communiqués de presse financiers sans barrière de consentement agressive)
        target_url = "https://www.globenewswire.com/"

        html_data = await scraper.get_page_html(target_url)

        print("\n--- DIAGNOSTIC DU SCRAPER ASYNCHRONE D'ACTUALITÉS (CORRIGÉ) ---")
        if html_data:
            articles = scraper.parse_news_titles(html_data)
            print(f"Total titres pertinents détectés : {len(articles)}")

            print("\n--- FOCUS SUR LES 5 DERNIÈRES ACTUALITÉS EXTRAITES ---")
            for article in articles[:5]:
                print(f"[{article['id']}] Titre : {article['title']}")
                print(f"    Lien : {article['link']}")
                print("-" * 40)
        else:
            print("Aucune donnée HTML n'a pu être collectée.")
        print("------------------------------------------------------\n")

    asyncio.run(main())
