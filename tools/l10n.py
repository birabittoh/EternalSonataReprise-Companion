"""Localised text for the extractors and gen_pack.py.

The game keeps every string in seven languages under the same BTX string id,
so a name resolved in English is resolved in the others by the same id. `L` is
an English string that carries those translations; the extractors write them
next to the English text and gen_maps_pack.py turns them into
pack/strings/<lang>.game.json (English string -> translation).

Languages: the pack's code, and the BTX block it reads. English is the source.
"""
import importlib.util
import re

CODES = ("it", "fr", "de", "es", "ja")
LANG = {"it": "ITA ", "fr": "FRA ", "de": "DEU ", "es": "ESP ", "ja": "JPN "}
SEP = {"ja": "、"}  # list separator; everything else uses ", "

_btx = {}


def load_btx(scripts_dir):
    """scripts/btx.py of the game repo (cached)."""
    key = str(scripts_dir)
    if key not in _btx:
        spec = importlib.util.spec_from_file_location("btx", scripts_dir / "btx.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _btx[key] = mod
    return _btx[key]


class L(str):
    """English text plus its translations: `.tr` maps a language code to text.
    Equal and hashed by the English text."""

    def __new__(cls, en, tr=None):
        s = super().__new__(cls, en)
        s.tr = {k: v for k, v in (tr or {}).items() if v and k in LANG}
        return s

    def in_lang(self, code):
        return str.__str__(self) if code == "en" else self.tr.get(code)


def part(x, code):
    """Text of x in a language; None when x has no translation. Plain strings
    (numbers, ids) are the same everywhere."""
    return x.in_lang(code) if isinstance(x, L) else str(x)


def fmt(name, *parts):
    """The template TPL[name] filled with parts, in every language they all have."""
    t = TPL[name]
    en = t["en"].format(*[part(p, "en") for p in parts])
    tr = {}
    for c in CODES:
        vals = [part(p, c) for p in parts]
        if None not in vals:
            tr[c] = t[c].format(*vals)
    return L(en, tr)


def join(items):
    items = list(items)
    tr = {}
    for c in CODES:
        vals = [part(i, c) for i in items]
        if None not in vals:
            tr[c] = SEP.get(c, ", ").join(vals)
    return L(", ".join(part(i, "en") for i in items), tr)


def changed(first, second):
    """An enemy that changes form in light or shadow: `first → second`."""
    tr = {c: f"{part(first, c)} → {part(second, c)}" for c in CODES
          if part(first, c) is not None and part(second, c) is not None}
    return L(f"{part(first, 'en')} → {part(second, 'en')}", tr)


def cat(*items):
    """Non empty items joined by a space."""
    items = [i for i in items if i]
    tr = {}
    for c in CODES:
        vals = [part(i, c) for i in items]
        if None not in vals:
            tr[c] = " ".join(vals)
    return L(" ".join(part(i, "en") for i in items), tr)


def apply(x, fn):
    """fn over the English text and every translation."""
    if not isinstance(x, L):
        return fn(x)
    return L(fn(str.__str__(x)), {c: fn(v) for c, v in x.tr.items()})


def shorten(x, fn):
    """fn (a cut to a length) applied to the English text; the translations are
    cut only when English was, so a label that fits stays equal to its detail."""
    if not isinstance(x, L):
        return fn(x)
    en = str.__str__(x)
    cut = fn(en)
    return L(cut, x.tr if cut == en else {c: fn(v) for c, v in x.tr.items()})


def tr_of(label, detail=None):
    """{code: {"label": .., "detail": ..}} for the translations that differ from English."""
    out = {}
    for c in CODES:
        e = {}
        for key, v in (("label", label), ("detail", detail)):
            t = v.tr.get(c) if isinstance(v, L) else None
            if t and t != str.__str__(v):
                e[key] = t
        if e:
            out[c] = e
    return out


# --- area titles -------------------------------------------------------------

UNISON = "Mysterious Unison: "
RELAY = {"it": "Stazione relè", "fr": "Station relais", "de": "Relaisstation",
         "es": "Estación de relevo", "ja": "中継所"}
FINAL = {"it": "Piano finale", "fr": "Étage final", "de": "Letztes Stockwerk",
         "es": "Planta final", "ja": "最終階"}


def decode(btx, raw, lang):
    """btx.decode, but Japanese as cp932: it also has the NEC characters
    (such as the roman numerals) that plain shift_jis turns into U+FFFD."""
    return raw.decode("cp932", "replace") if lang == "JPN " else btx.decode(raw, lang)


def _title_text(btx, raw, lang):
    return re.sub(r"<[^>]*>", "", decode(btx, raw, lang)).strip()


def _fix(text, english):
    """Some languages end the name with a stray colon."""
    if text.endswith(":") and not english.endswith(":"):
        text = text[:-1].rstrip()
    return text


def _unison(blobs, english, btx):
    """Mysterious Unison rooms are named by gen code from the floors a room is on
    ("... Basement Levels 1, 2, Final Floor"), so there is no string to look up.
    Rebuild it from the game's "Basement Level %d" name of the same file."""
    rest = english[len(UNISON):]
    nums = re.findall(r"\d+", rest)
    for _off, langs in reversed(blobs):
        raw = langs.get("USA ", {}).get(0)
        if raw is None or not decode(btx, raw, "USA ").startswith(UNISON + "Basement Level %d"):
            continue
        tr = {}
        for c, lang in LANG.items():
            r = langs.get(lang, {}).get(0)
            if not r:
                continue
            text = _title_text(btx, r, lang)
            m = re.match(r"^(.*?)(\s*[:：・]\s*)(.*)$" if c == "ja" else r"^(.*?)(\s*[:：]\s*)(.*)$", text)
            head, colon, body = (m.group(1), m.group(2), m.group(3)) if m else ("", "", text)
            parts = ([RELAY[c]] if rest.startswith("Relay Station") else []) \
                + ([body.replace("%d", SEP.get(c, ", ").join(nums))] if nums else []) \
                + ([FINAL[c]] if rest.endswith("Final Floor") else [])
            tr[c] = head + colon + SEP.get(c, ", ").join(parts)
        return tr
    return {}


def area_title_tr(data, english, btx):
    """{code: title} for a field area: the translations of the blob whose English
    string 0 is `english` (the docs name table was built from the same string)."""
    if not english or not data:
        return {}
    blobs = btx.find_btx(data)
    for _off, langs in reversed(blobs):
        raw = langs.get("USA ", {}).get(0)
        if raw is None or _title_text(btx, raw, "USA ") != english:
            continue
        tr = {}
        for c, lang in LANG.items():
            r = langs.get(lang, {}).get(0)
            t = _fix(_title_text(btx, r, lang), english) if r else ""
            if t and "[?]" not in t and "�" not in t:
                tr[c] = t
        return tr
    if english.startswith(UNISON):
        return _unison(blobs, english, btx)
    return {}


class Titles:
    """Area id -> L title, resolved on first use. `names` holds the English
    titles (the docs table), `read(file)` the decoded bytes of cfdata/<file>."""

    def __init__(self, names, read, btx):
        self.names, self.read, self.btx, self._c = names, read, btx, {}

    def get(self, area_id, default=None):
        en = self.names.get(area_id)
        if not en:
            return default
        if area_id not in self._c:
            self._c[area_id] = L(en, area_title_tr(self.read(area_id + ".e"), en, self.btx))
        return self._c[area_id]


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def note_tr(english, titles):
    """Translations of a hand written note; {area id} in them stands for that
    area's title in the language."""
    out = {}
    for c, tpl in NOTES.get(english, {}).items():
        ok = True
        for aid in _PLACEHOLDER.findall(tpl):
            t = titles.get(aid) if titles else None
            if not t or not t.in_lang(c):
                ok = False
        if ok:
            out[c] = _PLACEHOLDER.sub(lambda m: titles.get(m.group(1)).in_lang(c), tpl)
    return out


# --- authored text -----------------------------------------------------------
# Composed labels: one pattern per language, filled with localised names.

TPL = {
    "chest_named": {
        "en": "Chest: {0}", "it": "Forziere: {0}", "fr": "Coffre : {0}", "de": "Truhe: {0}",
        "es": "Cofre: {0}", "ja": "宝箱：{0}"},
    "hidden_named": {
        "en": "Hidden item: {0}", "it": "Oggetto nascosto: {0}", "fr": "Objet caché : {0}",
        "de": "Verstecktes Item: {0}", "es": "Objeto oculto: {0}", "ja": "隠しアイテム：{0}"},
    "session_named": {
        "en": "Score piece session: {0}", "it": "Sessione di brani musicali: {0}",
        "fr": "Session de partitions : {0}", "de": "Partitur-Session: {0}",
        "es": "Sesión de fragmentos de partitura: {0}", "ja": "スコアピースセッション：{0}"},
    "trade_place": {
        "en": "Quest {0}, {1}", "it": "Missione {0}, {1}", "fr": "Quête {0}, {1}", "de": "Quest {0}, {1}",
        "es": "Misión {0}, {1}", "ja": "クエスト{0}、{1}"},
    "trade_needs": {
        "en": "Needs: {0}", "it": "Serve: {0}", "fr": "Requis : {0}", "de": "Benötigt: {0}",
        "es": "Requiere: {0}", "ja": "必要な物：{0}"},
    "trade_handed": {
        "en": "Handed over: {0}", "it": "Consegnato: {0}", "fr": "Remis : {0}", "de": "Übergeben: {0}",
        "es": "Entregado: {0}", "ja": "渡した物：{0}"},
    "shop_named": {
        "en": "Shop ({0})", "it": "Negozio ({0})", "fr": "Magasin ({0})", "de": "Laden ({0})",
        "es": "Tienda ({0})", "ja": "ショップ({0})"},
    "shopinn_named": {
        "en": "Shop and inn ({0})", "it": "Negozio e locanda ({0})", "fr": "Magasin et auberge ({0})",
        "de": "Laden und Gasthaus ({0})", "es": "Tienda y posada ({0})", "ja": "ショップと宿屋({0})"},
    "inn_named": {
        "en": "Inn ({0})", "it": "Locanda ({0})", "fr": "Auberge ({0})", "de": "Gasthaus ({0})",
        "es": "Posada ({0})", "ja": "宿屋({0})"},
    "to_area": {
        "en": "To {0}", "it": "Verso {0}", "fr": "Vers {0}", "de": "Nach {0}", "es": "Hacia {0}",
        "ja": "{0}へ"},
    "gives": {
        "en": "Gives: {0}.", "it": "Regala: {0}.", "fr": "Donne : {0}.", "de": "Gibt: {0}.",
        "es": "Da: {0}.", "ja": "もらえるもの：{0}。"},
    "session_rewards": {
        "en": "Session rewards: {0}.", "it": "Premi della sessione: {0}.",
        "fr": "Récompenses de la session : {0}.", "de": "Session-Belohnungen: {0}.",
        "es": "Recompensas de la sesión: {0}.", "ja": "セッションの報酬：{0}。"},
    "shop_ids": {
        "en": "Shop ids {0}; the stock changes with the story.",
        "it": "ID negozio {0}: la merce cambia con la storia.",
        "fr": "ID de magasin {0} : le stock change au fil de l'histoire.",
        "de": "Laden-IDs {0}; das Sortiment ändert sich mit der Geschichte.",
        "es": "IDs de tienda {0}; el inventario cambia con la historia.",
        "ja": "ショップID {0}。品揃えはストーリーの進行で変わります。"},
    "encounter": {
        "en": "Encounter {0}", "it": "Incontro {0}", "fr": "Rencontre {0}", "de": "Begegnung {0}",
        "es": "Encuentro {0}", "ja": "エンカウント {0}"},
    "encounters": {
        "en": "Encounters {0}", "it": "Incontri {0}", "fr": "Rencontres {0}", "de": "Begegnungen {0}",
        "es": "Encuentros {0}", "ja": "エンカウント {0}"},
    "start_gear": {
        "en": "{0}'s starting gear", "it": "Equipaggiamento iniziale di {0}",
        "fr": "Équipement de départ de {0}", "de": "Startausrüstung von {0}",
        "es": "Equipo inicial de {0}", "ja": "{0}の初期装備"},
    "unison_chest": {
        "en": "Mysterious Unison basement level {0}, room {1} (layout {2}, shared by several floors)",
        "it": "Unisono misterioso, livello fondamenta {0}, stanza {1} (schema {2}, condiviso da più piani)",
        "fr": "Unisson mystérieux, sous-sol {0}, salle {1} (plan {2}, partagé par plusieurs étages)",
        "de": "Mysteriöses Unisono, Kellergeschoss {0}, Raum {1} (Layout {2}, von mehreren Etagen geteilt)",
        "es": "Unísono Misterioso, sótano nivel {0}, sala {1} (plano {2}, compartido por varias plantas)",
        "ja": "ユニゾン 地下{0}階、部屋{1}(レイアウト {2}、複数の階で共通)"},
}

# Fixed marker labels and details (no game name inside). gen_pack.py writes
# them to the committed pack/strings/<lang>.json.
FIXED = {
    "Chest": {"it": "Forziere", "fr": "Coffre", "de": "Truhe", "es": "Cofre", "ja": "宝箱"},
    "Hidden item": {"it": "Oggetto nascosto", "fr": "Objet caché", "de": "Verstecktes Item",
                    "es": "Objeto oculto", "ja": "隠しアイテム"},
    "Save point": {"it": "Punto di salvataggio", "fr": "Point de sauvegarde", "de": "Speicherpunkt",
                   "es": "Punto de guardado", "ja": "セーブポイント"},
    "Shop": {"it": "Negozio", "fr": "Magasin", "de": "Laden", "es": "Tienda", "ja": "ショップ"},
    "Shop and inn": {"it": "Negozio e locanda", "fr": "Magasin et auberge", "de": "Laden und Gasthaus",
                     "es": "Tienda y posada", "ja": "ショップと宿屋"},
    "Inn": {"it": "Locanda", "fr": "Auberge", "de": "Gasthaus", "es": "Posada", "ja": "宿屋"},
    "NPC": {"it": "PNG", "fr": "PNJ", "de": "NPC", "es": "PNJ", "ja": "NPC"},
    "Score piece session": {"it": "Sessione di brani musicali", "fr": "Session de partitions",
                            "de": "Partitur-Session", "es": "Sesión de fragmentos de partitura",
                            "ja": "スコアピースセッション"},
    "Exit": {"it": "Uscita", "fr": "Sortie", "de": "Ausgang", "es": "Salida", "ja": "出口"},
    "Examine": {"it": "Esamina", "fr": "Examiner", "de": "Untersuchen", "es": "Examinar", "ja": "調べる"},
    "Enemy": {"it": "Nemico", "fr": "Ennemi", "de": "Gegner", "es": "Enemigo", "ja": "敵"},
    "sparkle": {"it": "luccichio", "fr": "scintillement", "de": "Glitzern", "es": "destello", "ja": "きらめき"},
}

GROUPS = {  # map picker sections that are not a place name
    "Other": {"it": "Altro", "fr": "Autres", "de": "Sonstige", "es": "Otros", "ja": "その他"},
}

# Hand written score piece notes (extract_score_pieces.py). {area id} is
# replaced by that area's title; the quoted game lines are not repeated.
NOTES = {
    'An unnamed townsperson gives it in thanks ("Take this in thanks."), from chapter 6 '
    '(scenario 6050) once flags 1007, 1008 and 1009 are set; 1008 comes from an '
    'event in Baroque City: Guest Room (bqm41)': {
        "it": "Una persona senza nome lo dà in segno di gratitudine, dal capitolo 6 (scenario 6050), "
              "quando i flag 1007, 1008 e 1009 sono attivi; il 1008 arriva da un evento in {bqm41} (bqm41)",
        "fr": "Une personne sans nom le donne en remerciement, à partir du chapitre 6 (scénario 6050), "
              "une fois les drapeaux 1007, 1008 et 1009 activés ; le 1008 vient d'un événement dans {bqm41} (bqm41)",
        "de": "Eine namenlose Person gibt es als Dank, ab Kapitel 6 (Szenario 6050), sobald die Flags "
              "1007, 1008 und 1009 gesetzt sind; 1008 kommt aus einem Ereignis in {bqm41} (bqm41)",
        "es": "Una persona sin nombre lo da como agradecimiento, desde el capítulo 6 (escenario 6050), "
              "cuando están activos los indicadores 1007, 1008 y 1009; el 1008 sale de un evento en {bqm41} (bqm41)",
        "ja": "名もない町の人がお礼としてくれます。第6章(シナリオ6050)から、フラグ1007、1008、1009が"
              "立つと入手できます。1008は{bqm41}(bqm41)のイベントで立ちます"},
    'Reward for the score piece session with Easygoing Flat': {
        "it": "Premio della sessione di brani musicali con Bemolle tollerante",
        "fr": "Récompense de la session de partitions avec Bémol insouciant",
        "de": "Belohnung der Partitur-Session mit Lässiger Halbton",
        "es": "Recompensa de la sesión de fragmentos de partitura con Bemol Sencillo",
        "ja": "「きらくなフラット」とのスコアピースセッションの報酬"},
    'The Merchant at the forest entrance, talked to again after he mentions the '
    'Aria Temple Key ("Oh, by the way, I happened to find this.")': {
        "it": "Il Mercante all'ingresso della foresta, a cui parlare di nuovo dopo che nomina la "
              "Chiave del Tempio di Aria",
        "fr": "Le Marchand à l'entrée de la forêt, à qui reparler après qu'il a mentionné la "
              "Clé du temple d'Aria",
        "de": "Der Händler am Waldeingang; sprich ihn erneut an, nachdem er den "
              "Aria-Tempelschlüssel erwähnt hat",
        "es": "El Mercader de la entrada del bosque; vuelve a hablarle después de que mencione la "
              "Llave del templo de Aria",
        "ja": "森の入口にいる町人。「アリアのカギ」の話が出たあと、もう一度話しかけます"},
    'Reward for the score piece session with Disappointed Note': {
        "it": "Premio della sessione di brani musicali con Nota delusa",
        "fr": "Récompense de la session de partitions avec Note déçue",
        "de": "Belohnung der Partitur-Session mit Enttäuschte Note",
        "es": "Recompensa de la sesión de fragmentos de partitura con Nota Decepcionada",
        "ja": "「がっかりノート」とのスコアピースセッションの報酬"},
    'Plays on entering after the Sharp Mountains: Second Point event '
    '(bel02, walk in trigger 0x902a, sets flag 984) while flag 918 is clear': {
        "it": "Parte all'ingresso dopo l'evento {bel02} (bel02, innesco all'ingresso 0x902a, "
              "attiva il flag 984) mentre il flag 918 è disattivato",
        "fr": "Se lance à l'entrée après l'événement {bel02} (bel02, déclencheur d'entrée 0x902a, "
              "active le drapeau 984) tant que le drapeau 918 est désactivé",
        "de": "Läuft beim Betreten nach dem Ereignis {bel02} (bel02, Auslöser beim Betreten 0x902a, "
              "setzt Flag 984), solange Flag 918 nicht gesetzt ist",
        "es": "Se activa al entrar tras el evento {bel02} (bel02, disparador de entrada 0x902a, "
              "activa el indicador 984) mientras el indicador 918 está desactivado",
        "ja": "{bel02}(bel02)のイベント後に入ると発生します(進入トリガー0x902a、フラグ984を立てる)。"
              "フラグ918が立っていない間のみです"},
}
