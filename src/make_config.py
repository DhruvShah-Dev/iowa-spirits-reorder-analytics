"""Write config/vendors.csv and config/brands.csv. Edit the lists here, then rerun."""
import csv
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "config"

EXCLUDED = {  # vendor number: (category, reason)
    "240": ("global", "William Grant & Sons, global family-owned group"),
    "389": ("global", "Remy Cointreau, global group"),
    "830": ("global", "Four Roses, owned by Kirin; sale to Gallo reported in 2026"),
    "266": ("global", "Edrington, global group"),
    "130": ("global", "Disaronno / ILLVA Saronno, global group"),
    "115": ("global", "Constellation Brands"),
    "277": ("global", "Stoli Group, global group"),
    "293": ("global", "Jinro, owned by HiteJinro"),
    "978": ("global", "Deutsch Family, large national wine and spirits company"),
    "460": ("global", "Shaw-Ross, affiliate of a national distributor"),
    "482": ("global", "Sovereign Brands, fully consolidated by Pernod Ricard since 2022"),
    "217": ("store label", "Kirkland Signature, sold in warehouse clubs only"),
    "422": ("store label", "Kirkland Signature, sold in warehouse clubs only"),
    "842": ("store label", "Member's Mark, sold in warehouse clubs only"),
}
EXCLUDED_SOURCE = {"482": "https://uk.investing.com/news/stock-market-news/pernod-ricard-increases-its-stake-in-sovereign-brands-2781183"}

C, L, F, X, N = "confirmed", "likely", "flagged", "excluded", "not checked"
W = "https://en.wikipedia.org/wiki/Phillips_Distilling_Company"
INF = "https://topworkplaces.com/company/infinium-spirits"
PRE = "https://www.bevnet.com/spirits/2020/prestige-beverage-group-acquires-windsor-canadian-whisky-brand-from-beam-suntory"
LOFT = "https://businesswire.com/news/home/20250303703025/en/Lofted-Spirits-Established-to-Unite-Bardstown-Bourbon-Green-River-and-Lofted-Custom-Spirits-Brands"
APAX = "https://www.apax.com/news-views/apax-funds-to-acquire-controlling-stake-in-ole-smoky-distillery-from-centerview-capita/"
BRANDS = [  # brand, owner, pattern on the description, ownership check, source, note
    ("Cedar Ridge", "Cedar Ridge", "CEDAR RIDGE|(THE )?QUINTESSENTIAL", N, "", "Iowa distillery"),
    ("Slipknot", "Cedar Ridge", "SLIPKNOT", N, "", "Made by Cedar Ridge"),
    ("Blue Ox", "Blue Ox Spirits", "BLUE OX", N, "", ""),
    ("Revelton", "Revelton Distilling", "REVELTON", N, "", "Iowa distillery"),
    ("Cody Road", "Mississippi River Distilling", "CODY ROAD", N, "", "Iowa distillery"),
    ("Iowish Cream", "Mississippi River Distilling", "IOWISH", N, "", "Iowa distillery"),
    ("Prairie Fire", "Iowa Distilling", "PRAIRIE FIRE", N, "", "Iowa distillery"),
    ("Saints N Sinners", "Iowa Distilling", "SAINTS N", N, "", "Iowa distillery"),
    ("Gotcha", "Dehner Distillery", "GOTCHA", N, "", "Iowa distillery"),
    ("Swell", "Swell Liquor", "SWELL (VODKA|ZONE|PICKLE)", N, "", "Moved between vendor numbers"),
    ("Field of Dreams", "Field of Dreams Beverage", "FIELD OF DREAMS", N, "", ""),
    ("Sir Winston", "S&B Farms", "SIR WINSTON", N, "", "Iowa distillery"),
    ("Steeple Ridge", "Lonely Oak", "STEEPLE RIDGE", N, "", "Iowa distillery"),
    ("173 Craft", "173 Craft Distillery", "173 CRAFT", N, "", "Iowa distillery"),
    ("Century Farms", "American Heritage Distillers", "CENTURY FARMS", N, "", "Iowa distillery"),
    ("Templeton", "Infinium Spirits", "TEMPLETON", C, INF, "Family-owned importer and brand owner"),
    ("Corralejo", "Infinium Spirits", "CORRALEJO", F, INF, "Infinium imports it; producer ownership not checked"),
    ("Seagram's Vodka", "Infinium Spirits", "SEAGRAMS EXTRA SMOOTH", F, INF, "Name shared with brands of other companies"),
    ("UV", "Phillips Distilling", "UV ", C, W, "Moved between vendor numbers"),
    ("Phillips", "Phillips Distilling", "PHILLIPS ", C, W, "Moved between vendor numbers"),
    ("Row Vodka", "Phillips / USDP", "ROW VODKA", N, "", "Moved between vendor numbers"),
    ("Revel Stoke", "Phillips Distilling", "REVEL STOKE", C, W, "Moved between vendor numbers"),
    ("Kamora", "Phillips Distilling", "KAMORA", C, W, "Moved between vendor numbers"),
    ("Ice Hole", "Phillips / USDP", "ICE HOLE", N, "", "Moved between vendor numbers"),
    ("Finagrens", "Phillips / USDP", "FINAGRENS", N, "", "Moved between vendor numbers"),
    ("McCormick", "McCormick Distilling", "MCCORMICK", N, "", ""),
    ("Tequila Rose", "McCormick Distilling", "TEQUILA ROSE", N, "", ""),
    ("360 Vodka", "McCormick Distilling", "360 ", N, "", ""),
    ("Five Farms", "McCormick Distilling", "FIVE FARMS", N, "", ""),
    ("Five O'Clock", "Laird & Company", "FIVE O.CLOCK", C, "https://lairdandcompany.com/?p=997", "Family-owned"),
    ("Five Star", "Laird & Company", "FIVE STAR", C, "https://lairdandcompany.com/?p=997", "Family-owned"),
    ("Windsor Canadian", "Prestige Beverage Group", "WINDSOR (CANADIAN|APPLE|BLACK|RESERVE)", C, PRE, ""),
    ("Kinky", "Prestige Beverage Group", "KINKY", C, PRE, ""),
    ("Il Tramonto", "Prestige Beverage Group", "IL TRAMONTO", N, "", ""),
    ("2XO", "Prestige Beverage Group", "2XO", N, "", ""),
    ("Ole Smoky", "Ole Smoky Distillery", "OLE SMOKY", C, APAX, "Private equity owned (2022 deal)"),
    ("Bird Dog", "Western Spirits", "BIRD DOG", N, "", ""),
    ("Calumet Farm", "Western Spirits", "CALUMET", N, "", ""),
    ("Clase Azul", "Clase Azul", "CLASE AZUL", C, "https://www.forbes.com.au/news/entrepreneurs/how-clase-azul-built-a-billion-dollar-tequila-business-beyond-the-top-shelf/", "Founder-owned"),
    ("WhistlePig", "WhistlePig", "WHISTLEPIG", F, "https://whiskyadvocate.com/whistlepig-sells-minority-stake-moet-hennessy/", "Moet Hennessy holds a minority stake"),
    ("Michter's", "Chatham Imports", "MICHTERS", N, "", ""),
    ("Bardstown", "Lofted Spirits", "BARDSTOWN", C, LOFT, "Private equity owned"),
    ("Green River", "Lofted Spirits", "GREEN RIVER", C, LOFT, "Private equity owned"),
    ("Lalo", "Lalo Spirits", "LALO", N, "", ""),
    ("Empress 1908", "Milestone Brands", "EMPRESS", N, "", ""),
    ("Dulce Vida", "Milestone Brands", "DULCE VIDA", C, "https://www.thespiritsbusiness.com/2016/05/former-deep-eddy-ceo-acquires-tequila-brand/", ""),
    ("Western Son", "Western Son", "WESTERN SON", F, "https://www.dmagazine.com/publications/d-ceo/2025/august/western-son-vodka-holds-tight-to-small-town-roots-while-expanding-nationally/", "Sale to Splash Beverage Group reported, not closed as of Aug 2025"),
    ("Peerless", "Kentucky Peerless", "PEERLESS", N, "", ""),
    ("Don Agave", "John Ernest Distillery", "DON AGAVE", N, "", ""),
    ("New Riff", "New Riff Distilling", "NEW RIFF", N, "", ""),
    ("Starlight", "Huber Orchards", "STARLIGHT", N, "", ""),
    ("Jackson Morgan", "Spirits of Tennessee", "JACKSON MORGAN", N, "", ""),
    ("Redwood Empire", "Purple Brands", "REDWOOD EMPIRE", C, "https://purplebrands.com/about-us/", ""),
    ("Midnight Moon", "Piedmont Distillers", "MIDNIGHT MOON", N, "", ""),
    ("Sugarlands", "Sugarlands Distilling", "SUGARLANDS", N, "", ""),
    ("Adictivo", "Stoller Imports", "ADICTIVO", N, "", ""),
    ("G4", "American Spirits Exchange", "G4 ", N, "", "Moved between vendor numbers"),
    ("Pickle Shot", "American Spirits Exchange", "THE ORIGINAL PICKLE SHOT", N, "", ""),
    ("Twisted Shotz", "MHW (importer)", "TWISTED SHOTZ", N, "", ""),
    ("Chopin", "MHW (importer)", "CHOPIN", N, "", ""),
    ("Drumshanbo", "Palm Bay (importer)", "DRUMSHANBO", N, "", ""),
]

# Ownership research, December 2026. confirmed: a source names an independent owner. likely: a private company
# holds the brand and no large owner was found, but no source names its current owners. excluded: large owner.
A = "https://www.aol.com/iowa-enjoys-distillery-boom-grain-113022116.html"
OWNERSHIP = {
    "Cedar Ridge": (C, "https://insideuni.uni.edu/node/16483", "Quint family"),
    "Slipknot": (C, "https://corridorbusiness.com/cedar-ridge-distills-rock-star-whiskey-with-slipknot/", "Made by Cedar Ridge with the band"),
    "Blue Ox": (C, "https://nxtbook.com/leisuremedia360/leisure/iowa-spring-summer-2022/index.php?startid=11", "Gil Coosner, as of 2022"),
    "Revelton": (C, "https://wineindustryadvisor.com/2026/01/05/revelton-distilling-company-strengthens-executive-team/", "Rob and Christi Taylor"),
    "Cody Road": (C, "https://trademarks.justia.com/owners/mississippi-river-distilling-company-2174221", "Burchett brothers"),
    "Iowish Cream": (C, "https://trademarks.justia.com/owners/mississippi-river-distilling-company-2174221", "Burchett brothers"),
    "Prairie Fire": (C, "https://www.dmcityview.com/feature-2/2024/06/05/liquor-trends-in-central-iowa/", "Kyle Doyle, as of 2024"),
    "Saints N Sinners": (C, "https://www.dmcityview.com/feature-2/2024/06/05/liquor-trends-in-central-iowa/", "Kyle Doyle, as of 2024"),
    "Gotcha": (C, A, "Joseph Dehner; trademark held by Dehner Distillery"),
    "Swell": (L, "https://trademark.justia.com/owners/swell-liquor-llc-3007664", "Private Iowa company; owners not named. Moved between vendor numbers"),
    "Field of Dreams": (C, "https://www.ibj.com/articles/some-see-ghosts-in-the-field-of-dreams-drew-storen-saw-bourbon", "Founder Drew Storen and partners"),
    "Sir Winston": (C, "https://www.iasoybeans.com/newsroom/article/isr-november-2022-iowa-distillery-honors-veterans-grandfather", "Winkleman family"),
    "Steeple Ridge": (C, "https://traveliowa.com/places/lonely-oak-distillery/3575", "Hoffmann family"),
    "Century Farms": (C, "https://www.traveliowa.com/behind-the-scenes-century-farms-distillery", "Ryan and Amanda Bare"),
    "Row Vodka": (L, "https://admin.iowaabd.com/products/37663-row-vodka-750-ml", "Listed under United States Distilled Products, linked to Phillips; owner not named"),
    "Ice Hole": (C, "https://trademark.justia.com/756/67/icehole-75667043.html", "Trademark held by Phillips; Phillips family"),
    "Finagrens": (L, "", "Sold in Iowa by United States Distilled Products; no source names the brand owner"),
    "McCormick": (L, "https://en.wikipedia.org/wiki/McCormick_Distilling_Company", "Private company; current owners not confirmed"),
    "Tequila Rose": (L, "https://en.wikipedia.org/wiki/McCormick_Distilling_Company", "Private company; current owners not confirmed"),
    "360 Vodka": (L, "https://trademarks.justia.com/owners/mccormick-distilling-co-inc-2476414", "Private company; current owners not confirmed"),
    "Il Tramonto": (L, "https://prestigebevgroup.com/portfolio/il-tramonto/", "In Prestige's portfolio; brand owner not stated"),
    "2XO": (C, "https://bevnet.com/pr/2026/06/01/2xo-white-oak-rye-expands-nationally", "Prestige Beverage Group with blender Dixon Dedman"),
    "Bird Dog": (L, "https://trademarks.justia.com/owners/western-spirits-beverage-company-llc-2333915", "Private company; owners not named"),
    "Calumet Farm": (L, "https://trademarks.justia.com/owners/western-spirits-beverage-company-llc-2333915", "Private company; owners not named"),
    "Michter's": (C, "https://whiskyadvocate.com/michters-distillery-kentucky-bourbon-rye", "Chatham Imports, Magliocco family"),
    "Lalo": (X, "https://www.just-drinks.com/news/titos-buys-lalo-tequila-brand/", "Majority owned by Fifth Generation (Tito's) since September 2025"),
    "Empress 1908": (C, "https://www.shankennewsdaily.com/2022/06/21/31235/milestone-brands-gains-fast-rising-gin-label-in-acquisition-of-victoria-distillers/", "Milestone Brands; BDT Capital holds a minority stake"),
    "Peerless": (C, "https://kentuckypeerless.com/our-team/", "Taylor family"),
    "Don Agave": (L, "https://trademarks.justia.com/owners/john-ernest-distillery-inc-4354680", "Private Iowa company; owners not named"),
    "New Riff": (C, "https://www.bevnet.com/spirits/2024/its-not-about-selling-out-for-a-big-gain-six-questions-with-new-riff-distilling-founder-ken-lewis", "Lewis family"),
    "Starlight": (C, "https://www.sba.gov/success-story/deep-roots-bold-spirits-modern-vision", "Huber family"),
    "Jackson Morgan": (C, "https://www.businesswire.com/news/home/20250318466280/en/Jackson-Morgan-Southern-Cream-Brings-Back-Lemon-Icebox-and-Peaches-and-Cream-Liqueurs", "Family-owned"),
    "Midnight Moon": (C, "https://www.bevnet.com/pr/2025/01/24/midnight-moon-debuts-vanilla-moonshake--the-firstever-vanilla-moonshine-cream-liqueur", "Founder-led; Sazerac distributes it since January 2026 but no sale was reported"),
    "Adictivo": (C, "https://stollerimports.com/our-brands/addictivo-tequila/", "Gildardo Partida"),
    "G4": (C, "https://www.prnewswire.com/news-releases/newcomer-el-pandillo-rated-the-number-one-tequila-distillery-by-tastetequilacom-300754861.html", "Camarena family, as of 2018. Moved between vendor numbers"),
    "Pickle Shot": (C, "https://www.theoriginalpickleshot.com/pages/about-us", "Founder-owned, no outside investors"),
    "Twisted Shotz": (X, "https://www.asahibeerusa.com/about-us/history", "Owned by Asahi"),
    "Western Son": (X, "https://finance.yahoo.com/news/sazerac-strikes-deal-snap-western-111107177.html", "Bought by Sazerac, reported October 2025"),
    "WhistlePig": (L, "https://www.just-drinks.com/news/whistlepig-whiskey-sells-warehousing-facility/", "Private company; Moet Hennessy holds a minority stake, majority holder not public"),
    "Templeton": (C, "https://youngsholdings.com/business/", "Infinium Spirits, part of the Underwood family's Young's Holdings"),
    "Corralejo": (L, "https://infiniumspirits.com/", "Sold by family-owned Infinium; sources call the brand family-owned but do not say who holds it"),
    "Seagram's Vodka": (L, "https://infiniumspirits.com/", "Sold by family-owned Infinium; the Seagram's name may be used under license"),
}
BRANDS = [(b, o, pat, *OWNERSHIP.get(b, (chk, src, note))) for b, o, pat, chk, src, note in BRANDS]

if __name__ == "__main__":
    con = duckdb.connect()
    rows = con.execute(f"""SELECT vendor_number, max(vendor_name), round(sum(sales_dollars)) d
        FROM '{(ROOT / "data/raw/sales_2025.parquet").as_posix()}' GROUP BY 1
        HAVING sum(sales_dollars) BETWEEN 1e5 AND 5e6 ORDER BY d DESC""").fetchall()
    with open(CFG / "vendors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vendor_number", "vendor_name", "iowa_sales_2025", "decision", "reason", "source"])
        for vn, name, d in rows:
            x = EXCLUDED.get(vn)
            w.writerow([vn, name, int(d), "exclude" if x else "include",
                        f"{x[0]}: {x[1]}" if x else "", EXCLUDED_SOURCE.get(vn, "")])
    with open(CFG / "brands.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["brand", "owner", "pattern", "ownership_check", "source", "note"])
        w.writerows(BRANDS)
    print(len(rows), "vendors,", len(EXCLUDED), "excluded,", len(BRANDS), "candidate brands")
