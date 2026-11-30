"""Gift page: massage tickets.

Table gift_ticket: one row per ticket (minutes, body parts, Hungarian message, expiry, status).
The 54 starter tickets are inserted once, when the table is empty.
"""
from datetime import date, datetime

from db import get_cursor, SQL_PLACEHOLDER as P

EXPIRES = "2027-11-30"

# (minutes, body parts, message). 5 perc = one part; 45 perc = teljes test or 2-3 parts.
SEED = [
    # ---- 5 perc ----
    (5, ["talp"], "A talpadon több mint 7000 idegvégződés van – ez az 5 perc mindegyiknek szól. Lábat fel, szemet le!"),
    (5, ["váll"], "Gyors vállmentő akció: az egész napos görnyedést 5 perc alatt kisimítjuk. Sürgősségi jegy, bármikor beváltható."),
    (5, ["kéz"], "A kezed egész nap dolgozik érted – most egy kicsit ő is kényeztetést kap. A tenyérmasszázs a stresszt is oldja."),
    (5, ["nyak"], "Egy felnőtt fej kb. 5 kg – a nyakad ezt cipeli egész nap. Megérdemel 5 perc szabadságot."),
    (5, ["talp"], "Mini talpbuli: 5 perc, és garantáltan mosolyogsz. (Csiklandozás nem jár hozzá… talán.)"),
    (5, ["váll"], "Egy puszi és 5 perc vállgyúrás – a legjobb gyógyszer egy hosszú megbeszélés után."),
    (5, ["kéz"], "Billentyűzet-, telefon- és egérfáradtság ellen: 5 perc ujjtól csuklóig."),
    (5, ["nyak"], "Kapcsold ki a telefont, hajtsd le a fejed: 5 perc nyakmasszázs a képernyő-nyak ellen."),
    # ---- 10 perc ----
    (10, ["talp"], "A reflexológia szerint a talpon az egész test térképe megtalálható. 10 perc alatt bejárjuk az egészet."),
    (10, ["váll"], "A vállakban gyűlik össze a feszültség – most kiengedjük. Vegyél egy mély levegőt, és engedd el!"),
    (10, ["hát"], "10 perc hát, mert annyiszor hátad mögött voltam – most tényleg ott leszek, és gyúrok."),
    (10, ["láb"], "Sok lépés, sok lépcső – a vádlid most hálás lesz. A masszázs segíti a vérkeringést is."),
    (10, ["nyak", "váll"], "A nyak-váll duó a stressz kedvenc búvóhelye. 10 perc, és kilakoltatjuk onnan."),
    (10, ["kéz"], "A tenyérben 17 000 tapintásérzékelő van – ennyi okkal több, hogy jólessen ez a 10 perc."),
    (10, ["talp"], "Esti talpmasszázs = jobb alvás. Ezt a jegyet lefekvés előtt érdemes beváltani."),
    (10, ["nyak"], "10 perc nyak, hogy újra könnyedén körbenézhess – és meglásd, milyen szerencsés vagyok veled."),
    (10, ["váll"], "Vállveregetés helyett vállmasszázs: mert ügyes voltál, és ez jár neked."),
    (10, ["hát"], "A masszázs 10 perc alatt is csökkenti a kortizolszintet. Kevesebb stressz, több mosoly!"),
    # ---- 15 perc ----
    (15, ["hát"], "15 perc hát – lassú, mély mozdulatokkal. Csak feküdj, a többit bízd rám."),
    (15, ["talp", "láb"], "Talptól a térdig: 15 perc a lábaidnak, amelyek mindig hozzám hoznak."),
    (15, ["nyak", "váll"], "Ez a jegy a hosszú munkanapok ellenszere. Hatás: azonnali. Mellékhatás: elalvás."),
    (15, ["kéz", "váll"], "Kéztől a vállig: 15 perc a karjaidnak, amik a legjobb ölelést adják."),
    (15, ["talp"], "Tudtad? Az ókori Egyiptomban már 4000 éve masszírozták a talpat. Mi csak a hagyományt ápoljuk."),
    (15, ["láb"], "Fáradt lábakra csodaszer: 15 perc, és újra táncolni lesz kedved."),
    (15, ["hát"], "A hátmasszázs endorfint szabadít fel – a test saját boldogsághormonját. Ma ebből dupla adag jár."),
    (15, ["nyak", "váll"], "Kávé helyett: 15 perc nyak-váll, ami tényleg felfrissít."),
    (15, ["kéz", "talp"], "Két végpont, egy cél: hogy teljesen ellazulj. 15 perc kéz és talp."),
    (15, ["váll", "hát"], "A váll és a hát együtt tartja a világot – most én tartom őket egy kicsit."),
    # ---- 20 perc ----
    (20, ["hát", "váll"], "20 perc, amíg csak a lélegzésedre figyelsz. A többi az én dolgom."),
    (20, ["talp", "láb"], "Egy egész napnyi járás után ez a 20 perc a lábad nyaralása."),
    (20, ["nyak", "váll", "hát"], "A teljes felsőtest-reset: nyaktól a hát közepéig. Ajánlott edzés vagy hosszú utazás után."),
    (20, ["hát"], "Az érintés oxitocint, a „kötődéshormont” szabadítja fel. Ez a jegy tehát hivatalosan is szeretet."),
    (20, ["kéz", "váll"], "20 perc karra és vállra – hogy legközelebb még szorosabban ölelhess."),
    (20, ["talp"], "Hosszú talpmasszázs illóolajjal: válassz illatot, a többit én intézem."),
    (20, ["nyak", "hát"], "20 perc nyak és hát, mert megérdemled – nem kell hozzá ok, sem alkalom."),
    (20, ["láb", "talp"], "Masszázs után a lábak könnyebbnek érzik magukat – mintha szárnyuk nőne."),
    # ---- 30 perc ----
    (30, ["teljes test"], "Fél óra teljes test – a napod legjobb harminc perce. Kapcsold ki az órát, én figyelek az időre."),
    (30, ["hát", "váll", "nyak"], "30 perc felsőtest-kényeztetés: minden csomót megkeresünk és kioldunk."),
    (30, ["talp", "láb"], "Egy lábfürdő után 30 perc talp és láb: a pihenés profi szinten."),
    (30, ["teljes test"], "Tudtad? A rendszeres masszázs erősíti az immunrendszert. Ez a jegy tehát egészségügyi befektetés."),
    (30, ["hát", "kéz"], "Hát és kezek – két hely, ahol a fáradtság szeret elbújni. 30 perc alatt mind megtaláljuk."),
    (30, ["nyak", "váll"], "Hosszú, alapos nyak-váll masszázs. Utána a fejed is könnyebb lesz – a gondolataid is."),
    (30, ["teljes test"], "30 perc, hogy elfelejtsd a teendőlistát. Csak te, a csend és az én kezeim."),
    (30, ["láb", "hát"], "Lábtól a hátig: fél óra, amivel ma te vagy a főszereplő."),
    (30, ["talp", "váll"], "Két kedvenc pont, egy jegyen: talp és váll, 30 kényelmes percben."),
    # ---- 45 perc ----
    (45, ["teljes test"], "A nagy jegy: 45 perc teljes test. Gyertya, halk zene, és semmi sietség. Kívánságokat is teljesítünk."),
    (45, ["teljes test"], "45 perc teljes test, mert te vagy a legfontosabb. Beváltható bármikor – akár ma este."),
    (45, ["hát", "váll", "nyak"], "Prémium felsőtest-csomag: 45 perc nyak, váll és hát. A wellness-szállodák is irigykednek."),
    (45, ["talp", "láb", "hát"], "Lentről felfelé: talp, láb, végül a hát. 45 perc, ami után új ember leszel."),
    (45, ["teljes test"], "A legjobb ajándék az idő – ez a jegy 45 percet ad belőle, csak neked."),
    (45, ["kéz", "váll", "hát"], "45 perc: kezektől a vállakon át a hát aljáig. Ez a jegy egy kis szabadság a hétköznapokból."),
    (45, ["nyak", "talp"], "A két véglet: fejtől a talpig, 45 percben. A tested hálás lesz, és én is, hogy ezt adhatom."),
    (45, ["teljes test"], "Teljes test, 45 perc, határtalan szeretettel. Köszönöm, hogy vagy. ❤"),
    (45, ["láb", "hát"], "45 perc láb és hát – egy egész hét fáradtsága olvad el benne."),
]
assert len(SEED) == 54


def title(minutes, parts):
    return f"{minutes} perc {' + '.join(parts)}"


def seed_if_empty(cur):
    cur.execute("SELECT COUNT(*) AS n FROM gift_ticket")
    row = cur.fetchone()
    if (row["n"] if isinstance(row, dict) else row[0]) == 0:
        for m, parts, msg in SEED:
            cur.execute(f"INSERT INTO gift_ticket (minutes, parts, title, message, expires, status) VALUES ({P},{P},{P},{P},{P},{P})",
                        (m, ",".join(parts), title(m, parts), msg, EXPIRES, "available"))


def list_tickets():
    with get_cursor() as c:
        c.execute("SELECT * FROM gift_ticket ORDER BY id")
        rows = [dict(r) for r in c.fetchall()]
    today = date.today().isoformat()
    for r in rows:
        r["parts"] = r["parts"].split(",")
        r["expires"] = str(r["expires"])[:10]
        r["used_at"] = str(r["used_at"])[:19] if r.get("used_at") else None
        r["expired"] = r["status"] == "available" and today > r["expires"]
    return rows


def set_used(tid, used):
    with get_cursor() as c:
        c.execute(f"UPDATE gift_ticket SET status={P}, used_at={P} WHERE id={P}",
                  ("used" if used else "available", datetime.now().isoformat(timespec="seconds") if used else None, tid))
        if c.rowcount == 0:
            raise LookupError("Ticket not found.")
