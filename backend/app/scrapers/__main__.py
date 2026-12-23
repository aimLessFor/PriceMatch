"""Локальная проверка сборщиков без записей в базу."""
import argparse
import asyncio
from dataclasses import asdict
from decimal import Decimal
import json

from app.scrapers.parser_service import ParserService


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=20)
    lookup = commands.add_parser("lookup")
    lookup.add_argument("text_or_url")
    lookup.add_argument("--limit", type=int, default=20)
    lookup.add_argument("--min-price", type=Decimal)
    lookup.add_argument("--max-price", type=Decimal)
    product = commands.add_parser("product")
    product.add_argument("url")
    args = parser.parse_args()
    service = ParserService()
    if args.command == "lookup":
        try:
            result = await service.search_input(
                args.text_or_url, args.limit, min_price=args.min_price, max_price=args.max_price,
            )
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(asdict(result), default=str, ensure_ascii=False, indent=2))
        return
    if args.command == "search":
        results = await service.search(args.query, args.limit)
    else:
        scraper = next((scraper for scraper in service.scrapers.values()
                        if scraper.is_allowed_url(args.url)), None)
        if scraper is None:
            parser.error("Нужна ссылка на Ozon или Wildberries.")
        result = await scraper.get_product(args.url)
        results = {result.marketplace: result}
    print(json.dumps({market: asdict(result) for market, result in results.items()},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
