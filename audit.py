"""Offline check of Mauser sitemap coverage. No network, no persistent index."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree as ET

BASE = "https://mauser.pt/"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
IMAGE = "{http://www.google.com/schemas/sitemap-image/1.1}"
REF = re.compile(r"[0-9]{3}-[0-9]{4}(?:R[0-9]+)?")
PATH = re.compile(r"(?:[a-zA-Z0-9-]+(?:/[a-zA-Z0-9-]+)*)?")


def locations(file: Path):
    """Read only direct sitemap loc elements. Ignore image URLs and alternate languages."""
    if file.stat().st_size > 64 * 1024**2:
        raise ValueError(f"{file.name} exceeds 64 MiB")
    with file.open("rb") as stream:
        events = ET.iterparse(stream, events=("start", "end"))
        _, root = next(events)
        if root.tag != NS + "urlset":
            raise ValueError(f"Expected sitemap urlset in {file.name}")
        count = 0
        for event, node in events:
            if event != "end" or node.tag != NS + "url":
                continue
            loc = node.findtext(NS + "loc", "").strip()
            path = loc.removeprefix(BASE)
            if not loc.startswith(BASE) or not PATH.fullmatch(path):
                raise ValueError(f"Unexpected origin or URL format in {file.name}")
            count += 1
            if count > 100_000:
                raise ValueError("Too many entries")
            yield path, node.find(NS + "lastmod") is not None, node.find(IMAGE + "image") is not None
            root.remove(node)
        if not count:
            raise ValueError(f"Empty sitemap in {file.name}")


def audit(directory: Path):
    products = {}
    stats = {}
    for kind in ("products", "categories", "brands"):
        paths = set()
        dated = images = 0
        for path, has_date, has_image in locations(directory / f"{kind}.xml"):
            if path in paths:
                raise ValueError(f"Duplicate URL in {kind}")
            paths.add(path)
            dated += has_date
            images += has_image
            if kind == "products":
                sku, _, slug = path.partition("/")
                if not REF.fullmatch(sku) or not slug or "/" in slug:
                    raise ValueError("Unrecognised product path. Review reference format.")
                if sku in products:
                    raise ValueError(f"Multiple URLs for {sku}")
                products[sku] = slug
        stats[kind] = {"urls": len(paths), "with_lastmod": dated}
        if kind == "products":
            freq = Counter(products.values())
            variants = [sku for sku in products if len(sku) > 8]
            stats[kind].update(
                with_image=images,
                unique_references=len(products),
                suffixes=dict(Counter(sku[8:] for sku in variants)),
                variants_with_base=sum(sku[:8] in products for sku in variants),
                shared_slugs=sum(n > 1 for n in freq.values()),
                refs_sharing_slug=sum(n for n in freq.values() if n > 1),
            )
        elif kind == "categories":
            stats[kind].update(
                has_homepage="" in paths,
                non_root=len(paths - {""}),
                top_level=sum(bool(p) and "/" not in p for p in paths),
                max_depth=max(len(p.split("/")) for p in paths),
                missing_parent=sum("/" in p and p.rsplit("/", 1)[0] not in paths for p in paths),
                maker_paths=sum(p.split("/")[0] == "desenvolvimento-e-maker" for p in paths),
            )
    return stats, products


def search(products, query, limit=5):
    """Test candidate discovery only. No claims about titles, prices, specs or inventory."""
    query = query.strip()
    if not 1 <= limit <= 20 or not 1 <= len(query) <= 128:
        raise ValueError("Expected 1..128 query characters and a 1..20 limit")
    if REF.fullmatch(query.upper()):
        sku = query.upper()
        matches = [sku] if sku in products else []
        source = "exact_ref"
    else:
        plain = unicodedata.normalize("NFKD", query.casefold())
        words = re.findall("[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c)))
        if not words:
            raise ValueError("Expected letters or digits")
        tokens = set(words)
        phrase = "-" + "-".join(words) + "-"
        matches = [sku for sku, slug in products.items() if tokens.issubset(slug.lower().split("-"))]
        matches.sort(key=lambda sku: (phrase not in "-" + products[sku].lower() + "-", len(products[sku]), sku))
        source = "slug_tokens"
    return {
        "query": query,
        "matched_by": source,
        "total_candidates": len(matches),
        "products": [{"sku": sku, "url": BASE + sku + "/" + products[sku]} for sku in matches[:limit]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local products.xml, categories.xml and brands.xml")
    parser.add_argument("queries", nargs="*", help="Optional SKUs or literal slug words to test")
    args = parser.parse_args()
    try:
        stats, products = audit(args.directory)
        stats["queries"] = [search(products, q) for q in args.queries]
    except (OSError, ValueError, ET.ParseError) as error:
        parser.error(str(error))
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
