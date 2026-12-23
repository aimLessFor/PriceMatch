"""Локальный импорт сохранённого HTML. Дата истории соответствует времени импорта."""
import argparse
from pathlib import Path
from app.api.scraping import validate_product_url
from app.core.database import SessionLocal
from app.scrapers.parser_service import ParserService
from app.services.scraping_service import save_parsed_product

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market", choices=["ozon", "wildberries"])
    parser.add_argument("url")
    parser.add_argument("html", type=Path)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    validate_product_url(args.market, args.url)
    scraper = ParserService().scrapers[args.market]
    if not scraper.card_id(args.url):
        parser.error("Нужна полная ссылка на товар.")
    rows = scraper.parse_html(args.html.read_text(encoding="utf-8-sig"), args.url)
    if len(rows) != 1 or rows[0].price is None:
        parser.error("Не удалось определить единственный товар с ценой.")
    print(rows[0])
    if args.save:
        with SessionLocal() as db:
            offer = save_parsed_product(db, rows[0])
            print("product_id", offer.product_id, "offer_id", offer.id)
    else:
        print("Предпросмотр. Проверьте название, артикул и цену. Для записи добавьте --save.")

if __name__ == "__main__":
    main()
