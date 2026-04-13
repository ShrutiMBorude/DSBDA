"""
E-Commerce Product Scraper
===========================
Legally scrapes product data from:
  - books.toscrape.com  (built-for-scraping sandbox — fully legal)

Pattern is identical to what you'd use for any e-commerce site.
To use with Amazon/Flipkart, plug in their Official APIs instead
(Amazon Product Advertising API / Flipkart Affiliate API).

Requirements:
    pip install requests beautifulsoup4 rich pandas

Usage:
    python ecommerce_scraper.py                  # scrape all categories
    python ecommerce_scraper.py --pages 3        # first 3 pages only
    python ecommerce_scraper.py --category mystery --pages 2
    python ecommerce_scraper.py --output results # custom output filename
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import json
import time
import argparse
import sys
import re
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.panel import Panel
from rich import print as rprint

# ── Config ──────────────────────────────────────────────────────────────────

BASE_URL      = "https://books.toscrape.com"
CATALOGUE_URL = f"{BASE_URL}/catalogue"
HEADERS       = {
    "User-Agent": "Mozilla/5.0 (compatible; EcomScraper/1.0; +educational-use)",
    "Accept-Language": "en-US,en;q=0.9",
}
DELAY_SECONDS = 1.0   # polite delay between requests

console = Console()

# ── Helpers ──────────────────────────────────────────────────────────────────

RATING_MAP = {
    "One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5
}

def fetch_page(url: str) -> BeautifulSoup | None:
    """Fetch a URL and return a BeautifulSoup object, or None on failure."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        console.print(f"[red]⚠  Failed to fetch {url}: {e}[/red]")
        return None


def parse_price(raw: str) -> float:
    """Convert '£12.99' → 12.99"""
    cleaned = raw.replace(",", "").strip()
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", cleaned)
    if not match:
        raise ValueError(f"Could not parse price from {raw!r}")
    return float(match.group(1))


def get_categories(soup: BeautifulSoup) -> dict[str, str]:
    """Return {category_name: url} from sidebar nav."""
    cats = {}
    nav = soup.select("ul.nav-list li ul li a")
    for a in nav:
        name = a.text.strip().lower()
        href = a["href"]
        url  = f"{BASE_URL}/{href}"
        cats[name] = url
    return cats


def scrape_product_detail(url: str) -> dict:
    """Scrape the detail page of a single product for extra fields."""
    soup = fetch_page(url)
    if not soup:
        return {}

    detail = {}

    # Description
    desc_tag = soup.select_one("#product_description ~ p")
    detail["description"] = desc_tag.text.strip() if desc_tag else "N/A"

    # Product info table (UPC, product type, tax, availability, reviews)
    table = soup.select("table.table tr")
    for row in table:
        key = row.select_one("th").text.strip()
        val = row.select_one("td").text.strip()
        key_clean = key.lower().replace(" ", "_")
        detail[key_clean] = val

    return detail


def scrape_listing_page(url: str) -> tuple[list[dict], str | None]:
    """
    Scrape one listing page.
    Returns (list_of_products, next_page_url_or_None).
    """
    soup = fetch_page(url)
    if not soup:
        return [], None

    products = []
    articles = soup.select("article.product_pod")

    for article in articles:
        # Basic fields from listing
        title_tag  = article.select_one("h3 a")
        title      = title_tag["title"] if title_tag else "Unknown"
        detail_rel = title_tag["href"] if title_tag else ""
        # Fix relative URL
        if detail_rel.startswith("../"):
            detail_rel = detail_rel.replace("../../", "")
            detail_url = f"{CATALOGUE_URL}/{detail_rel}"
        else:
            detail_url = f"{CATALOGUE_URL}/{detail_rel}"

        price_tag  = article.select_one("p.price_color")
        price      = parse_price(price_tag.text) if price_tag else 0.0

        avail_tag  = article.select_one("p.availability")
        in_stock   = "in stock" in (avail_tag.text.lower() if avail_tag else "")

        rating_tag = article.select_one("p.star-rating")
        rating_cls = rating_tag["class"][1] if rating_tag else "Zero"
        rating     = RATING_MAP.get(rating_cls, 0)

        product = {
            "title"     : title,
            "price_gbp" : price,
            "rating"    : rating,
            "in_stock"  : in_stock,
            "detail_url": detail_url,
        }
        products.append(product)

    # Next page?
    next_btn = soup.select_one("li.next a")
    next_url = None
    if next_btn:
        next_href = next_btn["href"]
        # Build correct next URL depending on context
        if "catalogue" in url:
            base = url.rsplit("/", 1)[0]
            next_url = f"{base}/{next_href}"
        else:
            next_url = f"{CATALOGUE_URL}/{next_href}"

    return products, next_url


# ── Main scrape orchestrator ──────────────────────────────────────────────────

def run_scraper(
    category:    str | None = None,
    max_pages:   int        = 5,
    fetch_details: bool     = True,
    output_name: str        = "scraped_products",
):
    console.print(Panel.fit(
        "[bold cyan]🛒  Flipkart Book Scrapper[/bold cyan]\n"
        "[dim]Targeting: flipkart.com (legal sandbox)[/dim]",
        border_style="cyan"
    ))

    # Determine start URL
    if category:
        # Get category URL from homepage
        soup_home = fetch_page(BASE_URL)
        if not soup_home:
            console.print("[red]Cannot reach the site.[/red]")
            return
        cats = get_categories(soup_home)
        if category.lower() not in cats:
            available = ", ".join(sorted(cats.keys()))
            console.print(f"[red]Category '{category}' not found.[/red]")
            console.print(f"[yellow]Available: {available}[/yellow]")
            return
        start_url = cats[category.lower()]
        console.print(f"[green]📂 Category:[/green] {category}  →  {start_url}")
    else:
        start_url = f"{CATALOGUE_URL}/page-1.html"
        console.print("[green]📂 Scraping:[/green] all categories")

    # Crawl listing pages
    all_products = []
    current_url  = start_url
    page_num     = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("[cyan]Scraping listing pages...", total=max_pages)

        while current_url and page_num < max_pages:
            page_num += 1
            progress.update(task, description=f"[cyan]Page {page_num}/{max_pages}  {current_url[-50:]}")
            products, next_url = scrape_listing_page(current_url)
            all_products.extend(products)
            current_url = next_url
            progress.advance(task)
            time.sleep(DELAY_SECONDS)

    console.print(f"\n[bold green]✓ Found {len(all_products)} products on listing pages[/bold green]")

    # Optionally fetch detail pages
    if fetch_details and all_products:
        console.print("\n[yellow]📄 Fetching product detail pages...[/yellow]")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            console=console,
        ) as progress:
            task2 = progress.add_task("[yellow]Detail pages", total=len(all_products))
            for p in all_products:
                detail = scrape_product_detail(p["detail_url"])
                p.update(detail)
                progress.advance(task2)
                time.sleep(DELAY_SECONDS)
        console.print("[bold green]✓ Detail pages scraped[/bold green]")

    return all_products


# ── Output & Display ──────────────────────────────────────────────────────────

def display_table(products: list[dict], limit: int = 20):
    """Pretty-print a sample of products in the terminal."""
    table = Table(
        title=f"🛍  Scraped Products  (showing {min(limit, len(products))} of {len(products)})",
        border_style="bright_blue",
        header_style="bold magenta",
        show_lines=True,
    )
    table.add_column("#",         style="dim",    width=4)
    table.add_column("Title",     style="cyan",   max_width=40, no_wrap=True)
    table.add_column("Price £",   style="green",  width=9)
    table.add_column("Rating",    width=9)
    table.add_column("In Stock",  width=9)
    table.add_column("UPC",       style="dim",    width=14)

    stars = {5:"⭐⭐⭐⭐⭐", 4:"⭐⭐⭐⭐", 3:"⭐⭐⭐", 2:"⭐⭐", 1:"⭐", 0:"—"}

    for i, p in enumerate(products[:limit], 1):
        table.add_row(
            str(i),
            p.get("title",    "—"),
            f"{p.get('price_gbp', 0):.2f}",
            stars.get(p.get("rating", 0), "—"),
            "✅" if p.get("in_stock") else "❌",
            p.get("upc", "—"),
        )

    console.print(table)


def save_outputs(products: list[dict], base_name: str):
    """Save to CSV and JSON."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    csv_path  = f"{base_name}_{ts}.csv"
    json_path = f"{base_name}_{ts}.json"

    df = pd.DataFrame(products)
    df.to_csv(csv_path, index=False, encoding="utf-8")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(products, f, indent=2, ensure_ascii=False)

    console.print(f"\n[bold]💾 Saved:[/bold]")
    console.print(f"   [green]CSV  →[/green] {csv_path}")
    console.print(f"   [green]JSON →[/green] {json_path}")
    return csv_path, json_path


def print_stats(products: list[dict]):
    """Print summary statistics."""
    if not products:
        return
    df = pd.DataFrame(products)
    console.print(Panel(
        f"[bold]Total products :[/bold] {len(df)}\n"
        f"[bold]Avg price (£)  :[/bold] {df['price_gbp'].mean():.2f}\n"
        f"[bold]Min price (£)  :[/bold] {df['price_gbp'].min():.2f}\n"
        f"[bold]Max price (£)  :[/bold] {df['price_gbp'].max():.2f}\n"
        f"[bold]In stock       :[/bold] {df['in_stock'].sum()} / {len(df)}\n"
        f"[bold]Avg rating     :[/bold] {df['rating'].mean():.2f} / 5",
        title="📊 Summary Statistics",
        border_style="green",
    ))


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Legal e-commerce product scraper (books.toscrape.com)"
    )
    parser.add_argument("--category",     type=str, default=None,
                        help="Category name (e.g. mystery, travel, science)")
    parser.add_argument("--pages",        type=int, default=5,
                        help="Max listing pages to scrape (default: 5)")
    parser.add_argument("--no-details",   action="store_true",
                        help="Skip scraping individual product detail pages")
    parser.add_argument("--output",       type=str, default="scraped_products",
                        help="Base filename for output files (no extension)")
    parser.add_argument("--show",         type=int, default=20,
                        help="Number of rows to show in terminal table (default: 20)")
    args = parser.parse_args()

    products = run_scraper(
        category       = args.category,
        max_pages      = args.pages,
        fetch_details  = not args.no_details,
        output_name    = args.output,
    )

    if not products:
        console.print("[red]No products scraped. Exiting.[/red]")
        sys.exit(1)

    display_table(products, limit=args.show)
    print_stats(products)
    save_outputs(products, args.output)

    console.print("\n[bold cyan]✅ Done! Happy analysing 🎉[/bold cyan]\n")


if __name__ == "__main__":
    main()