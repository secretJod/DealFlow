"""Seed a realistic, varied inventory for search / RAG testing (issue #50).

    python manage.py seed_listings                 # 200 listings, seed 42 (no-op if already seeded)
    python manage.py seed_listings --reset         # delete seeded data, then seed again
    python manage.py seed_listings --count 500 --seed 7

Output is deterministic for a given --seed/--count, so search and RAG evals
can reference the same inventory on every machine. Seeded rows are owned by
users named ``seed_*`` (unusable passwords); nothing else is touched.

Listings are created with bulk_create, which skips post_save signals. If the
embedding pipeline (#17) is installed, run its backfill command afterwards.
"""
import random
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from src.listings.models import Listing

SEED_USER_PREFIX = "seed_"

CITIES = [
    "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Pune", "Kolkata",
    "Ahmedabad", "Jaipur", "Lucknow", "Kochi", "Chandigarh", "Indore", "Bhopal",
    "Nagpur", "Surat", "Gurugram", "Noida", "Coimbatore", "Visakhapatnam",
]

SELLERS = [
    "aarav_m", "priya_s", "rohan_k", "ananya_r", "vikram_p", "sneha_g", "arjun_n",
    "kavya_t", "rahul_d", "meera_j", "imran_q", "neha_b", "siddharth_v", "fatima_z",
]

# condition label -> multiplier applied after age depreciation
CONDITIONS = [
    ("like new", 1.00), ("excellent", 0.92), ("good", 0.80), ("fair", 0.65),
]

# (category, title template, new price INR, yearly depreciation, feature phrases)
# {v} in a title is filled from the variants list.
CATALOG = [
    # --- Phones ---
    ("Electronics", "Apple iPhone {v}", ["13 128GB", "14 128GB", "15 256GB", "12 64GB", "15 Pro 256GB"],
     [52000, 62000, 80000, 38000, 120000], 0.22, ["Face ID works perfectly", "battery health {bh}%", "original box and cable", "no scratches on screen"]),
    ("Electronics", "Samsung Galaxy {v}", ["S23 8/256", "S22 8/128", "A54 8/128", "M34 6/128", "S24 Ultra 12/256"],
     [75000, 55000, 34000, 17000, 125000], 0.25, ["AMOLED display", "with fast charger", "always used with cover", "dual SIM"]),
    ("Electronics", "OnePlus {v}", ["11R 8/128", "Nord CE 3 8/128", "12 12/256", "10 Pro 12/256"],
     [40000, 25000, 65000, 60000], 0.27, ["Warp charging", "Alert slider works", "smooth 120Hz screen"]),
    ("Electronics", "Redmi {v}", ["Note 13 Pro 8/256", "Note 12 6/128", "12 5G 4/64"],
     [26000, 16000, 12000], 0.30, ["good battery backup", "bill available", "minor scratch on back"]),
    ("Electronics", "Google Pixel {v}", ["7a 8/128", "8 8/128", "6a 6/128"],
     [40000, 70000, 30000], 0.25, ["best camera in this range", "stock Android", "screen guard applied"]),
    # --- Laptops / tablets ---
    ("Electronics", "Apple MacBook {v}", ["Air M1 8/256", "Air M2 8/256", "Pro 14 M3 16/512"],
     [85000, 105000, 170000], 0.15, ["battery cycle count {cc}", "macOS updated", "with original charger", "no dents"]),
    ("Electronics", "Dell {v} laptop", ["Inspiron 15 i5 12th gen", "XPS 13 i7", "Vostro 14 i3"],
     [62000, 130000, 42000], 0.20, ["16GB RAM upgraded", "SSD 512GB", "Windows 11 licensed", "backlit keyboard"]),
    ("Electronics", "HP {v} laptop", ["Pavilion 14 Ryzen 5", "Victus gaming RTX 3050", "15s i3"],
     [58000, 75000, 38000], 0.22, ["good for college", "gaming ready", "fresh Windows install"]),
    ("Electronics", "Lenovo {v}", ["ThinkPad E14 i5", "IdeaPad Slim 3 Ryzen 7", "Legion 5 RTX 4060"],
     [65000, 55000, 115000], 0.20, ["sturdy build", "keyboard is excellent", "under warranty till next year"]),
    ("Electronics", "Apple iPad {v}", ["9th gen 64GB WiFi", "Air 5th gen 64GB", "Pro 11 128GB"],
     [30000, 55000, 80000], 0.18, ["with Apple Pencil", "used for notes only", "cover included"]),
    # --- TV / audio / camera / gaming ---
    ("Electronics", "{v} Smart TV", ["Samsung 43\" 4K", "LG 55\" OLED", "Mi 32\" HD", "Sony Bravia 50\" 4K"],
     [32000, 120000, 14000, 65000], 0.18, ["wall mount included", "remote works fine", "Netflix and Prime built in"]),
    ("Electronics", "{v}", ["Sony WH-1000XM4 headphones", "boAt Airdopes 141", "JBL Flip 6 speaker", "Apple AirPods Pro 2"],
     [25000, 1500, 11000, 24000], 0.25, ["noise cancellation is great", "full charge lasts all day", "case has minor marks"]),
    ("Electronics", "{v} camera", ["Canon EOS 1500D DSLR", "Sony Alpha a6400 mirrorless", "GoPro Hero 11"],
     [36000, 78000, 40000], 0.15, ["shutter count {sc}", "kit lens included", "extra battery", "bag and SD card"]),
    ("Gaming", "{v}", ["Sony PlayStation 5 disc edition", "Xbox Series S", "Nintendo Switch OLED", "PS4 Slim 1TB"],
     [54000, 34000, 32000, 25000], 0.18, ["two controllers", "with 3 games", "never opened, no issues", "box available"]),
    # --- Vehicles ---
    ("Vehicles", "Royal Enfield {v}", ["Classic 350", "Hunter 350", "Bullet 350", "Himalayan 411"],
     [210000, 165000, 180000, 230000], 0.10, ["{km} km driven", "single owner", "insurance valid", "new tyres", "RC transfer on the spot"]),
    ("Vehicles", "Honda {v}", ["Activa 6G", "Shine 125", "Dio", "CB350"],
     [80000, 85000, 75000, 210000], 0.10, ["{km} km driven", "serviced regularly at showroom", "mileage around 50 kmpl"]),
    ("Vehicles", "Bajaj {v}", ["Pulsar NS200", "Pulsar 150", "Dominar 400"],
     [150000, 115000, 235000], 0.11, ["{km} km driven", "second owner", "all papers clear"]),
    ("Vehicles", "{v} electric scooter", ["Ather 450X", "Ola S1 Pro", "TVS iQube"],
     [150000, 140000, 125000], 0.14, ["{km} km driven", "battery health good", "home charger included"]),
    ("Vehicles", "Maruti Suzuki {v}", ["Swift VXi", "Baleno Zeta", "Wagon R LXi", "Dzire ZXi"],
     [700000, 850000, 560000, 800000], 0.09, ["{km} km driven", "petrol", "first owner", "full service history"]),
    ("Vehicles", "Hyundai {v}", ["i20 Asta", "Creta SX diesel", "Grand i10 Nios"],
     [900000, 1600000, 700000], 0.09, ["{km} km driven", "sunroof", "accident free"]),
    ("Sports", "{v} bicycle", ["Hero Sprint 26T", "Btwin Rockrider ST100", "Firefox Bad Attitude", "Hercules Roadeo"],
     [9000, 18000, 22000, 12000], 0.15, ["21 gears", "disc brakes", "used for weekend rides", "new chain"]),
    # --- Furniture ---
    ("Furniture", "{v}", ["3-seater fabric sofa", "L-shaped sofa set", "Sheesham wood dining table 6-seater",
                          "Queen size bed with storage", "Study table with chair", "Wooden wardrobe 3-door",
                          "Ergonomic office chair", "Bookshelf 5-tier", "Coffee table"],
     [28000, 45000, 38000, 32000, 9000, 26000, 14000, 6000, 7000], 0.12,
     ["solid wood", "pickup only", "moving out sale", "no stains", "easy to dismantle"]),
    # --- Appliances ---
    ("Home Appliances", "{v}", ["LG 260L double-door fridge", "Samsung 7kg front-load washing machine",
                                "Whirlpool 190L single-door fridge", "Voltas 1.5 ton split AC",
                                "IFB 25L convection microwave", "Kent RO water purifier", "Philips air fryer",
                                "Dyson V11 vacuum cleaner", "Bajaj mixer grinder"],
     [28000, 34000, 16000, 38000, 14000, 16000, 9000, 48000, 3500], 0.14,
     ["working perfectly", "inverter compressor", "5 star rating", "installation not included", "bill and warranty card"]),
    # --- Fashion / books / sports / misc ---
    ("Fashion", "{v}", ["Nike Air Jordan 1 (UK 9)", "Adidas Ultraboost (UK 8)", "Levi's denim jacket (M)",
                        "Banarasi silk saree", "Fossil analog watch", "Ray-Ban Aviator sunglasses", "Woodland leather boots (UK 10)"],
     [14000, 16000, 5000, 18000, 11000, 9000, 6000], 0.30,
     ["worn only twice", "100% original", "bill available", "perfect for weddings"]),
    ("Books", "{v}", ["UPSC prelims book set (15 books)", "JEE Main + Advanced HC Verma + DC Pandey set",
                      "Harry Potter complete box set", "NEET biology NCERT + MTG set", "Engineering 1st year books"],
     [6000, 2500, 4500, 3000, 2000], 0.20, ["no highlighting", "latest edition", "some notes in margins"]),
    ("Sports", "{v}", ["SG cricket kit full", "Yonex badminton racquet Astrox", "Decathlon treadmill",
                       "Adjustable dumbbells 20kg pair", "Nivia football", "Yoga mat + blocks"],
     [12000, 9000, 35000, 7000, 1200, 1500], 0.20, ["barely used", "home use only", "pickup preferred"]),
    ("Musical Instruments", "{v}", ["Yamaha F310 acoustic guitar", "Casio CT-S300 keyboard", "Fender Squier Stratocaster",
                                    "Tabla set (dayan + bayan)"],
     [10000, 12000, 22000, 8000], 0.12, ["comes with carry bag", "sounds great", "beginner friendly", "recently tuned"]),
]

OPENERS = [
    "Selling my {t}.", "{t} for sale.", "Urgent sale: {t}.", "Well-maintained {t} available.",
    "Upgrading, so selling my {t}.", "Relocating out of {city}, need to sell {t}.",
]
CLOSERS = [
    "Price slightly negotiable.", "Fixed price, no lowballers please.", "Serious buyers only.",
    "Can share more photos on chat.", "Cash or UPI accepted.", "Available for viewing on weekends.", "",
]


def _round_price(value):
    step = 1000 if value >= 20000 else 100 if value >= 2000 else 50
    return Decimal(max(step, round(value / step) * step))


def generate(count=200, seed=42):
    """Return a deterministic list of listing dicts (no DB access)."""
    rng = random.Random(seed)
    # flatten catalog into (category, title, new_price, depreciation, features)
    products = []
    for category, tmpl, variants, prices, dep, feats in CATALOG:
        for v, p in zip(variants, prices):
            products.append((category, tmpl.format(v=v), p, dep, feats))

    rows = []
    for i in range(count):
        # cycle through every product before repeating, so variety is maximal
        if i % len(products) == 0:
            order = products[:]
            rng.shuffle(order)
        category, title, new_price, dep, feats = order[i % len(products)]
        city = rng.choice(CITIES)
        age = rng.choice([0, 0.5, 1, 1, 2, 2, 3, 4, 5])
        cond, cond_mult = rng.choice(CONDITIONS if age else CONDITIONS[:2])
        price = new_price * ((1 - dep) ** age) * cond_mult * rng.uniform(0.92, 1.08)

        fill = {"bh": rng.randint(78, 100), "cc": rng.randint(20, 400), "sc": rng.randint(2, 30) * 1000,
                "km": rng.randint(1, 60) * 1000 if age else rng.randint(1, 9) * 100}
        picked = [f.format(**fill) for f in rng.sample(feats, k=min(len(feats), rng.randint(1, 3)))]
        age_txt = "bought last month" if age == 0 else f"{'6 months' if age == 0.5 else f'{age:g} year' + ('s' if age > 1 else '')} old"
        description = " ".join(filter(None, [
            rng.choice(OPENERS).format(t=title, city=city),
            f"Condition: {cond}, {age_txt}.",
            (", ".join(picked)[:1].upper() + ", ".join(picked)[1:] + ".") if picked else "",
            rng.choice(CLOSERS),
        ]))
        rows.append({
            "title": title,
            "description": description,
            "price": _round_price(price),
            "category": category,
            "location": city,
            "seller": SELLERS[i % len(SELLERS)],
        })
    return rows


class Command(BaseCommand):
    help = "Seed ~200 realistic Indian marketplace listings for search/RAG testing (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=200, help="Number of listings (default 200)")
        parser.add_argument("--seed", type=int, default=42, help="Random seed for deterministic output (default 42)")
        parser.add_argument("--reset", action="store_true", help="Delete previously seeded users/listings first")

    @transaction.atomic
    def handle(self, *args, count, seed, reset, **opts):
        if count < 1:
            raise CommandError("--count must be >= 1")
        seed_users = User.objects.filter(username__startswith=SEED_USER_PREFIX)
        if reset:
            deleted = Listing.objects.filter(owner__in=seed_users).count()
            seed_users.delete()  # cascades to their listings
            self.stdout.write(f"Removed {deleted} seeded listings.")
        elif Listing.objects.filter(owner__in=seed_users).exists():
            n = Listing.objects.filter(owner__in=seed_users).count()
            self.stdout.write(self.style.WARNING(f"Already seeded ({n} listings). Use --reset to re-seed."))
            return

        rows = generate(count=count, seed=seed)
        owners = {}
        for name in sorted({r["seller"] for r in rows}):
            user = User(username=SEED_USER_PREFIX + name, email=f"{name}@seed.dealflow.invalid")
            user.set_unusable_password()
            user.save()
            owners[name] = user

        Listing.objects.bulk_create([
            Listing(owner=owners[r.pop("seller")], **r) for r in rows
        ])
        cats = sorted({r["category"] for r in rows})
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(rows)} listings across {len(cats)} categories and "
            f"{len({r['location'] for r in rows})} cities (seed={seed})."
        ))
        self.stdout.write("If embeddings (#17) are enabled, run their backfill command next.")
