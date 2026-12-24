"""UI copy of the pack in it, fr, de, es and ja (English lives in gen_pack.py).

Character names, "Score Piece", "Harmony Chain" and the
other game terms are the game's own wording in each language, so the app reads
like the game. Tuples are ordered it, fr, de, es, ja.
"""
from l10n import CODES

assert CODES == ("it", "fr", "de", "es", "ja")


def pick(row, code):
    return row[CODES.index(code)]


CATEGORIES = {
    "party": ("Gruppo", "Groupe", "Gruppe", "Grupo", "パーティ"),
    "magic": ("Magie", "Magies", "Magie", "Magia", "魔法"),
    "scorepieces": ("Brani musicali", "Partitions", "Partituren", "Fragmentos de partitura", "スコアピース"),
    "music": ("Musica e piano", "Musique et piano", "Musik und Klavier", "Música y piano", "ミュージックとピアノ"),
    "photos": ("Foto", "Photos", "Fotos", "Fotos", "写真"),
    "battle": ("Battaglia", "Combat", "Kampf", "Batalla", "バトル"),
    "costumes": ("Costumi", "Costumes", "Kostüme", "Trajes", "衣装"),
    "encore": ("Encore", "Encore", "Encore", "Encore", "アンコール"),
    "general": ("Viaggio", "Voyage", "Reise", "Viaje", "冒険"),
}

# Home tiles: the view, or "goals:<category>" for the tiles that share a view.
TILES = {
    "overview": ("Panoramica", "Aperçu", "Übersicht", "Resumen", "概要"),
    "timeline": ("Progressi giornalieri", "Progression du jour", "Tagesfortschritt", "Progreso diario", "日ごとの進捗"),
    "party": CATEGORIES["party"],
    "map": ("Mappe", "Cartes", "Karten", "Mapas", "マップ"),
    "sessions": ("Sessioni di brani musicali", "Sessions de partitions", "Partitur-Sessions",
                 "Sesiones de fragmentos de partitura", "スコアピースセッション"),
    "trades": ("Missioni di scambio", "Quêtes d'échange", "Tauschquests", "Misiones de intercambio", "物々交換クエスト"),
    "equipment": ("Equipaggiamento", "Équipement", "Ausrüstung", "Equipo", "装備"),
    "goals:scorepieces": CATEGORIES["scorepieces"],
    "goals:battle": CATEGORIES["battle"],
    "goals:costumes": ("Costumi", "Costumes", "Kostüme", "Trajes", "衣装"),
    "photos": ("Screenshot", "Captures d'écran", "Screenshots", "Capturas de pantalla", "スクリーンショット"),
    "album": ("Foto", "Photos", "Fotos", "Fotos", "写真"),
    "trophies": ("Trofei", "Trophées", "Trophäen", "Trofeos", "トロフィー"),
    "stats": ("Statistiche", "Statistiques", "Statistiken", "Estadísticas", "統計"),
    "settings": ("Impostazioni", "Réglages", "Einstellungen", "Ajustes", "設定"),
}

# Plain strings the PWA shows from the pack's English text (breakdown groups).
TEXT = {
    # The game's own title: Japan has another.
    "Eternal Sonata": ("Eternal Sonata", "Eternal Sonata", "Eternal Sonata", "Eternal Sonata",
                       "トラスティベル ～ショパンの夢～"),
    # The in-game photo album (album page in tools/gen_pack.py).
    "Photos": TILES["album"],
    "Developing": ("In sviluppo", "Développement en cours", "Wird entwickelt", "Revelando", "現像中"),
    "First play": ("Prima partita", "Première partie", "Erster Durchgang", "Primera partida", "1周目"),
    "Encore": ("Encore", "Encore", "Encore", "Encore", "アンコール"),
    # The session list (tools/gen_maps_pack.py challenges(), sessions page in tools/gen_pack.py).
    "Score piece sessions": TILES["sessions"],
    "Session reward": ("Premio di una sessione", "Récompense de session", "Sessionbelohnung", "Recompensa de sesión", "セッション報酬"),
    "Session rewards collected": ("Ricompense delle sessioni ottenute", "Récompenses de session obtenues",
                                  "Gesammelte Session-Belohnungen", "Recompensas de sesión obtenidas", "獲得したセッション報酬"),
    "Score Pieces": CATEGORIES["scorepieces"],
    # The trading quests (tools/gen_maps_pack.py trades()).
    "Trading quests": TILES["trades"],
    "Two chains of trades, each step needing the item from the one before. "
    "The ticks follow the loaded save, so a new Encore run starts over.": (
        "Due catene di scambi: ogni passo richiede l'oggetto del precedente. Le spunte seguono il "
        "salvataggio caricato, quindi una nuova partita Encore riparte da zero.",
        "Deux chaînes d'échanges : chaque étape demande l'objet de la précédente. Les coches suivent la "
        "sauvegarde chargée, une nouvelle partie Encore repart donc de zéro.",
        "Zwei Tauschketten: Jeder Schritt braucht den Gegenstand aus dem vorigen. Die Häkchen folgen dem "
        "geladenen Spielstand, ein neuer Encore-Durchgang beginnt also von vorn.",
        "Dos cadenas de intercambios: cada paso pide el objeto del anterior. Las marcas siguen la partida "
        "cargada, así que una nueva partida Encore empieza de cero.",
        "2つの物々交換の連鎖です。各段階では、前の段階で手に入れた物が必要です。チェックはロード中の"
        "セーブデータに従うため、アンコールを始めると最初からになります。"),
    "Trade items": ("Oggetti di scambio", "Objets d'échange", "Tauschgegenstände", "Objetos de intercambio", "交換アイテム"),
    "Trade": ("Scambio", "Échange", "Tausch", "Intercambio", "交換"),
    "Quest 1": ("Missione 1", "Quête 1", "Quest 1", "Misión 1", "クエスト1"),
    "Quest 2": ("Missione 2", "Quête 2", "Quest 2", "Misión 2", "クエスト2"),
    "20 monster photos": ("20 foto di mostri", "20 photos de monstres", "20 Monsterfotos", "20 fotos de monstruos", "モンスターの写真20枚"),
    "Photo request accepted": ("Richiesta di foto accettata", "Demande de photos acceptée", "Fotowunsch angenommen",
                               "Petición de fotos aceptada", "写真の依頼を引き受けた"),
    "Rested at the hotel": ("Riposo in hotel", "Repos à l'hôtel", "Im Hotel übernachtet", "Descanso en el hotel", "ホテルで休んだ"),
    "Seal opened": ("Sigillo aperto", "Sceau ouvert", "Siegel geöffnet", "Sello abierto", "封印が解けた"),
    # The equipment list (tools/gen_maps_pack.py equipment()).
    "Equipment": TILES["equipment"],
    "Weapons": ("Armi", "Armes", "Waffen", "Armas", "武器"),
    "Armor": ("Armature", "Armures", "Rüstungen", "Armaduras", "防具"),
    "Equipment found": ("Equipaggiamento trovato", "Équipement trouvé", "Gefundene Ausrüstung", "Equipo encontrado", "見つけた装備"),
    # Where equipment is found (SOURCE_KINDS in tools/gen_pack.py).
    "Chest": ("Forziere", "Coffre", "Truhe", "Cofre", "宝箱"),
    "Hidden item": ("Oggetto nascosto", "Objet caché", "Verstecktes Item", "Objeto oculto", "隠しアイテム"),
    "Mysterious Unison": ("Unisono misterioso", "Unisson mystérieux", "Geheimnisvolles Unisono", "Unísono misterioso", "ミステリアスユニゾン"),
    "Shop": ("Negozio", "Boutique", "Laden", "Tienda", "ショップ"),
    "Gift": ("Regalo", "Cadeau", "Geschenk", "Regalo", "もらえる物"),
    "Enemy drop": ("Bottino nemico", "Butin d'ennemi", "Gegnerbeute", "Botín de enemigo", "敵のドロップ"),
    "Starting gear": ("Equipaggiamento iniziale", "Équipement de départ", "Startausrüstung", "Equipo inicial", "初期装備"),
    # The party page (tools/gen_pack.py party_page()).
    "Party": CATEGORIES["party"],
    "Light": ("Luce", "Lumière", "Licht", "Luz", "光"),
    "Dark": ("Oscurità", "Ombre", "Dunkel", "Oscuridad", "闇"),
    "Echoes": ("Echi", "Échos", "Echos", "Ecos", "エコー"),
    "Costumes": CATEGORIES["costumes"],
    "HP": ("PS", "PV", "LP", "PS", "HP"),
    # Day and night versions of a map (tools/gen_maps_pack.py alt_groups()).
    "Day": ("Giorno", "Jour", "Tag", "Día", "昼"),
    "Evening": ("Sera", "Soir", "Abend", "Tarde", "夕方"),
    "Night": ("Notte", "Nuit", "Nacht", "Noche", "夜"),
    # Layouts (tools/gen_maps_pack.py LAYOUTS).
    "First visit": ("Prima visita", "Première visite", "Erster Besuch", "Primera visita", "初回"),
    "Later visits": ("Visite successive", "Visites suivantes", "Spätere Besuche", "Visitas posteriores", "再訪時"),
    "Room at the west end": ("Stanza all'estremità ovest", "Salle à l'extrémité ouest", "Raum am Westende",
                             "Sala en el extremo oeste", "部屋：西端"),
    "Room at the east end": ("Stanza all'estremità est", "Salle à l'extrémité est", "Raum am Ostende",
                             "Sala en el extremo este", "部屋：東端"),
    "Room near the center": ("Stanza vicino al centro", "Salle près du centre", "Raum nahe der Mitte",
                             "Sala cerca del centro", "部屋：中央寄り"),
    "Room in the east half": ("Stanza nella metà est", "Salle dans la moitié est", "Raum in der Osthälfte",
                              "Sala en la mitad este", "部屋：東側"),
    "Room in the west half": ("Stanza nella metà ovest", "Salle dans la moitié ouest", "Raum in der Westhälfte",
                              "Sala en la mitad oeste", "部屋：西側"),
    "Accessories": ("Accessori", "Accessoires", "Accessoires", "Accesorios", "アクセサリー"),
    "Pick a score piece to play along with these NPCs. Each result gives its own reward once, "
    "and you can play again as often as you like.": (
        "Scegli un brano musicale da suonare con questi personaggi. Ogni risultato dà il suo premio una "
        "sola volta, e puoi suonare di nuovo quante volte vuoi.",
        "Choisissez une partition à jouer avec ces personnages. Chaque résultat donne sa propre récompense "
        "une seule fois, et vous pouvez rejouer autant de fois que vous le voulez.",
        "Wähle eine Partitur, um mit diesen Personen zu spielen. Jedes Ergebnis bringt seine eigene "
        "Belohnung einmal, und du kannst so oft spielen, wie du willst.",
        "Elige un fragmento de partitura para tocar con estos personajes. Cada resultado da su propia "
        "recompensa una sola vez, y puedes volver a tocar cuantas veces quieras.",
        "スコアピースを選んで、この人たちとセッションしよう。結果ごとの報酬は一度だけもらえ、"
        "何度でも挑戦できる。"),
}

CHARACTERS = {  # official names; Beat, Viola, Falsetto and March change per language
    "allegretto": ("Allegretto", "Allegretto", "Allegretto", "Allegretto", "アレグレット"),
    "polka": ("Polka", "Polka", "Polka", "Polka", "ポルカ"),
    "beat": ("Beat", "Piccolo", "Beat", "Beat", "ビート"),
    "frederic": ("Frederic", "Frédéric", "Frédéric", "Frederic", "ショパン"),
    "viola": ("Viola", "Harpe", "Viola", "Arpa", "ビオラ"),
    "salsa": ("Salsa", "Salsa", "Salsa", "Salsa", "サルサ"),
    "jazz": ("Jazz", "Jazz", "Jazz", "Jazz", "ジルバ"),
    "falsetto": ("Mazurka", "Mazurka", "Mazurka", "Mazurka", "ファルセット"),
    "claves": ("Claves", "Claves", "Claves", "Claves", "クラベス"),
    "march": ("Marcia", "Marcia", "Gavotte", "Marcha", "マーチ"),
    "crescendo": ("Crescendo", "Crescendo", "Crescendo", "Crescendo", "クレッシェンド"),
    "serenade": ("Serenata", "Sérénade", "Serenade", "Serenata", "セレナーデ"),
}

# Description of a magic goal; the title is the magic's own name from the game.
MAGIC_LEARNED = {"en": "Learned by {name}.", "it": "Appresa da {name}.", "fr": "Apprise par {name}.",
                 "de": "Erlernt von {name}.", "es": "La aprende {name}.", "ja": "{name}が習得する。"}

# Per language wording. {n}, {name}, {nth} are filled by milestone_text().
W = {
    "it": {
        "joined": ("{name} si unisce al gruppo", "Recluta {name} nel gruppo."),
        "roster": ("L'ensemble al completo", "Recluta tutti i {count} personaggi giocabili."),
        "counts": {10: "dieci", 12: "dodici"},
        "score_pieces": ("Collezione di brani musicali", "Trova ogni brano musicale nascosto nel mondo."),
        "score_piece": ("Brano musicale {n}", "Trova il brano musicale numero {n} su 32."),
        "first_battle": ("Primo scontro", "Inizia una battaglia."),
        "first_victory": ("Prima vittoria", "Vinci una battaglia."),
        "battles_won_100": ("Esecutore esperto", "Vinci 100 battaglie."),
        "first_harmony_chain": ("In armonia", "Realizza una Catena d'armonia in battaglia."),
        "first_parry": ("Tempismo perfetto", "Para un attacco nemico in battaglia."),
        "first_critical": ("Colpo da maestro", "Metti a segno un colpo critico in battaglia."),
        "first_counterattack": ("Risposta a tono", "Contrattacca un nemico."),
        "photo_best": ("Il migliore in mostra", "Scatta una foto che ottenga il massimo grado di qualità."),
        "encore_1": ("Encore", "Inizia una seconda partita con Encore."),
        "encore_3": ("Ancora Encore", "Raggiungi Encore 3."),
        "level": "Livello di {name}",
    },
    "fr": {
        "joined": ("{name} rejoint le groupe", "Recruter {name} dans le groupe."),
        "roster": ("L'ensemble au complet", "Recruter les {count} personnages jouables."),
        "counts": {10: "dix", 12: "douze"},
        "score_pieces": ("Collection de partitions", "Trouver toutes les partitions cachées dans le monde."),
        "score_piece": ("Partition {n}", "Trouver la partition numéro {n} sur 32."),
        "first_battle": ("Première rencontre", "Lancer un combat."),
        "first_victory": ("Première victoire", "Gagner un combat."),
        "battles_won_100": ("Artiste chevronné", "Gagner 100 combats."),
        "first_harmony_chain": ("En harmonie", "Réussir une Chaîne d'harmonie en combat."),
        "first_parry": ("Bien synchronisé", "Parer une attaque ennemie en combat."),
        "first_critical": ("Touche juste", "Infliger un coup critique en combat."),
        "first_counterattack": ("Réplique", "Contre-attaquer un ennemi."),
        "photo_best": ("Meilleure photo", "Prendre une photo qui obtient le meilleur rang de qualité."),
        "encore_1": ("Encore", "Commencer une seconde partie avec Encore."),
        "encore_3": ("Encore, encore", "Atteindre Encore 3."),
        "level": "{name} : niveau",
    },
    "de": {
        "joined": ("{name} schließt sich der Gruppe an", "Rekrutiere {name} für die Gruppe."),
        "roster": ("Das ganze Ensemble", "Rekrutiere alle {count} spielbaren Charaktere."),
        "counts": {10: "zehn", 12: "zwölf"},
        "score_pieces": ("Partitursammlung", "Finde alle in der Welt versteckten Partiturteile."),
        "score_piece": ("Partitur {n}", "Finde Partitur Nummer {n} von 32."),
        "first_battle": ("Erste Begegnung", "Beginne einen Kampf."),
        "first_victory": ("Erster Sieg", "Gewinne einen Kampf."),
        "battles_won_100": ("Erfahrener Künstler", "Gewinne 100 Kämpfe."),
        "first_harmony_chain": ("Im Einklang", "Lande eine Harmoniekette im Kampf."),
        "first_parry": ("Gut getimt", "Pariere einen gegnerischen Angriff im Kampf."),
        "first_critical": ("Treffer ins Schwarze", "Lande einen kritischen Treffer im Kampf."),
        "first_counterattack": ("Gegenschlag", "Kontere einen Gegner mit einem Gegenangriff."),
        "photo_best": ("Bestes Foto", "Mache ein Foto, das den höchsten Qualitätsrang erhält."),
        "encore_1": ("Encore", "Beginne einen zweiten Durchgang mit Encore."),
        "encore_3": ("Noch einmal Encore", "Erreiche Encore 3."),
        "level": "Level von {name}",
    },
    "es": {
        "joined": ("{name} se une al grupo", "Recluta a {name} para el grupo."),
        "roster": ("El conjunto completo", "Recluta a los {count} personajes jugables."),
        "counts": {10: "diez", 12: "doce"},
        "score_pieces": ("Colección de partituras", "Encuentra todos los fragmentos de partitura escondidos por el mundo."),
        "score_piece": ("Fragmento de partitura {n}", "Encuentra el fragmento de partitura número {n} de 32."),
        "first_battle": ("Primer encuentro", "Inicia una batalla."),
        "first_victory": ("Primera victoria", "Gana una batalla."),
        "battles_won_100": ("Intérprete experimentado", "Gana 100 batallas."),
        "first_harmony_chain": ("En armonía", "Consigue una Cadena armónica en batalla."),
        "first_parry": ("A tiempo", "Para un ataque enemigo en batalla."),
        "first_critical": ("Dar en la tecla", "Asesta un golpe crítico en batalla."),
        "first_counterattack": ("Devolver el golpe", "Contraataca a un enemigo."),
        "photo_best": ("La mejor foto", "Haz una foto que obtenga el rango de calidad más alto."),
        "encore_1": ("Encore", "Empieza una segunda partida con Encore."),
        "encore_3": ("Otra vez Encore", "Alcanza Encore 3."),
        "level": "Nivel de {name}",
    },
    "ja": {
        "joined": ("{name}が仲間になる", "{name}をパーティに加える。"),
        "roster": ("全員集合", "プレイアブルキャラクター{count}人全員を仲間にする。"),
        "counts": {10: "10", 12: "12"},
        "score_pieces": ("スコアピースコレクション", "世界に隠されたスコアピースをすべて見つける。"),
        "score_piece": ("スコアピース{n}", "全32個のうち{n}番のスコアピースを見つける。"),
        "first_battle": ("初めての遭遇", "バトルを開始する。"),
        "first_victory": ("初勝利", "バトルに勝利する。"),
        "battles_won_100": ("歴戦の演奏家", "バトルに100回勝利する。"),
        "first_harmony_chain": ("ハーモニー", "バトルでハーモニーチェインを決める。"),
        "first_parry": ("絶妙なタイミング", "バトルで敵の攻撃をパリィする。"),
        "first_critical": ("会心の一撃", "バトルでクリティカルヒットを出す。"),
        "first_counterattack": ("反撃開始", "敵に反撃する。"),
        "photo_best": ("ベストショット", "最高ランクの品質の写真を撮影する。"),
        "encore_1": ("アンコール", "アンコールで2周目を開始する。"),
        "encore_3": ("もう一度アンコール", "アンコール3に到達する。"),
        "level": "{name}のレベル",
    },
}

STATS = {  # stat id -> it, fr, de, es, ja ("level_<character>" uses W[lang]["level"])
    "play_time": ("Tempo di gioco", "Temps de jeu", "Spielzeit", "Tiempo de juego", "プレイ時間"),
    "chapter": ("Capitolo attuale", "Chapitre actuel", "Aktuelles Kapitel", "Capítulo actual", "現在の章"),
    "scenario": ("Contatore scenario", "Compteur de scénario", "Szenario-Zähler", "Contador de escenario",
                 "シナリオカウンター"),
    "area_time": ("Tempo in ogni area", "Temps passé dans chaque zone", "Zeit in jedem Gebiet",
                  "Tiempo en cada zona", "エリアごとの滞在時間"),
    "gold": ("Oro", "Pièces", "Gold", "Oro", "所持金"),
    "gamerscore": ("Gamerscore", "Gamerscore", "Gamerscore", "Gamerscore", "ゲーマースコア"),
    "areas_visited": ("Aree visitate", "Zones visitées", "Betretene Gebiete", "Zonas visitadas", "訪れたエリア"),
    "cutscenes_watched": ("Scene d'intermezzo viste", "Cinématiques vues", "Gesehene Zwischensequenzen",
                          "Escenas vistas", "見たイベントシーン"),
    "saves_made": ("Salvataggi effettuati", "Sauvegardes effectuées", "Spielstände gespeichert",
                   "Partidas guardadas", "セーブ回数"),
    "battles_started": ("Battaglie iniziate", "Combats lancés", "Begonnene Kämpfe", "Batallas iniciadas",
                        "開始したバトル"),
    "battles_won": ("Battaglie vinte", "Combats gagnés", "Gewonnene Kämpfe", "Batallas ganadas", "勝利したバトル"),
    "battles_lost": ("Sconfitte", "Défaites", "Niederlagen", "Derrotas", "敗北"),
    "battles_fled": ("Fughe dalla battaglia", "Combats fuis", "Geflohene Kämpfe", "Huidas de batalla",
                     "逃走したバトル"),
    "enemies_defeated": ("Nemici sconfitti", "Ennemis vaincus", "Besiegte Gegner", "Enemigos derrotados", "倒した敵"),
    "party_knockouts": ("Membri del gruppo KO", "Membres du groupe mis K.O.", "K.o. gegangene Gruppenmitglieder",
                        "Miembros del grupo derribados", "戦闘不能になった仲間"),
    "criticals": ("Colpi critici", "Coups critiques", "Kritische Treffer", "Golpes críticos", "クリティカルヒット"),
    "parries": ("Parate", "Parades", "Paraden", "Paradas", "パリィ"),
    "harmony_chains": ("Catene d'armonia", "Chaînes d'harmonie", "Harmonieketten", "Cadenas armónicas",
                       "ハーモニーチェイン"),
    "counterattacks": ("Contrattacchi", "Contre-attaques", "Gegenangriffe", "Contraataques", "反撃"),
    "items_used": ("Oggetti usati in battaglia", "Objets utilisés en combat", "Im Kampf benutzte Items",
                   "Objetos usados en batalla", "バトルで使ったアイテム"),
    "score_pieces_found": ("Brani musicali trovati", "Partitions trouvées", "Gefundene Partituren",
                           "Fragmentos de partitura encontrados", "見つけたスコアピース"),
    "piano_unlocked": ("Brani per piano sbloccati", "Morceaux de piano débloqués", "Freigeschaltete Klavierstücke",
                       "Piezas de piano desbloqueadas", "解放したピアノ曲"),
    "music_unlocked": ("Tracce musicali sbloccate", "Morceaux de musique débloqués", "Freigeschaltete Musikstücke",
                       "Pistas de música desbloqueadas", "解放したミュージック"),
    "photos_in_album": ("Foto nell'album", "Photos dans l'album", "Fotos im Album", "Fotos en el álbum",
                        "アルバム内の写真"),
    "photos_taken": ("Foto scattate", "Photos prises", "Aufgenommene Fotos", "Fotos hechas", "撮影した写真"),
    "photos_developed": ("Foto sviluppate", "Photos développées", "Entwickelte Fotos", "Fotos reveladas", "現像した写真"),
    "items_distinct": ("Oggetti diversi posseduti", "Objets différents possédés", "Verschiedene Items im Besitz",
                       "Objetos distintos en posesión", "所持しているアイテムの種類"),
    "costumes_found": ("Costumi trovati", "Costumes trouvés", "Gefundene Kostüme", "Trajes encontrados", "見つけた衣装"),
    "encore_count": ("Numero di Encore", "Nombre d'Encore", "Encore-Zähler", "Número de Encore", "アンコール回数"),
}

PLACES = {  # where the costumes are found
    "coda": ("Alle Rovine di Coda", "Ruines de Coda", "Coda-Ruinen", "Ruinas de Coda", "トゥコーダ遺跡"),
    "lament": ("Lament", "Lament", "Lament", "Lament", "ラメント"),
    "sewers": ("Fogne di Ritardando", "Égouts de Ritardando", "Kanalisation, Ritardando",
               "Cloacas de Ritardando", "リタルダント用水路"),
    "tenuto": ("Villaggio di Tenuto", "Village de Tenuto", "Tenuto", "Aldea Tenuto", "テヌート村"),
}

# Costume milestones: id -> (character, title index, place, found in a chest).
COSTUMES = {
    "costume_allegretto_2": ("allegretto", 0, "coda", True),
    "costume_polka_2": ("polka", 0, "lament", True),
    "costume_polka_3": ("polka", 1, "tenuto", False),
    "costume_beat_2": ("beat", 0, "sewers", True),
}
COSTUME_W = {  # (title, second title, found in a chest, found in Polka's house)
    "it": ("Nuovo costume di {name}", "Secondo nuovo costume di {name}",
           "Si trova in uno scrigno. Luogo: {place}.", "Si trova nella casa di Polka. Luogo: {place}."),
    "fr": ("Nouveau costume : {name}", "Nouveau costume 2 : {name}",
           "Dans un coffre. Lieu : {place}.", "Dans la maison de Polka. Lieu : {place}."),
    "de": ("Neues Kostüm von {name}", "Zweites neues Kostüm von {name}",
           "In einer Truhe zu finden. Ort: {place}.", "Im Haus von Polka zu finden. Ort: {place}."),
    "es": ("Traje nuevo de {name}", "Segundo traje nuevo de {name}",
           "Está en un cofre. Lugar: {place}.", "Está en la casa de Polka. Lugar: {place}."),
    "ja": ("{name}の新衣装", "{name}の新衣装2", "宝箱にある。場所: {place}", "ポルカの家にある。場所: {place}"),
}

SIMPLE = ("score_pieces", "first_battle", "first_victory", "battles_won_100", "first_harmony_chain", "first_parry",
          "first_critical", "first_counterattack", "photo_best", "encore_1", "encore_3")


def milestone_text(code, mid, characters, roster_count=None):
    """(title, description) of a milestone id in a language, or None if the id
    has no translation. `characters` lists the ids gen_pack knows."""
    w = W[code]
    if mid in SIMPLE and mid in w:
        return w[mid]
    if mid.startswith("joined_") and mid[7:] in characters:
        name = pick(CHARACTERS[mid[7:]], code)
        return w["joined"][0].format(name=name), w["joined"][1].format(name=name)
    if mid in ("party_roster", "party_roster_ps3"):
        count = w["counts"][12 if mid.endswith("ps3") else 10]
        return w["roster"][0], w["roster"][1].format(count=count)
    if mid in COSTUMES:
        who, nth, place, chest = COSTUMES[mid]
        t = COSTUME_W[code]
        return (t[nth].format(name=pick(CHARACTERS[who], code)),
                t[2 if chest else 3].format(place=pick(PLACES[place], code)))
    if mid.startswith("score_piece_") and mid[12:].isdigit():
        n = int(mid[12:])
        return w["score_piece"][0].format(n=n), w["score_piece"][1].format(n=n)
    return None
