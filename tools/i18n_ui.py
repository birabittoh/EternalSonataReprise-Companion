"""UI copy of the pack in it, fr, de, es and ja (English lives in gen_pack.py).

Character, chapter and piece names, "Score Piece", "Harmony Chain" and the
other game terms are the game's own wording in each language, so the app reads
like the game. Tuples are ordered it, fr, de, es, ja.
"""
from l10n import CODES

assert CODES == ("it", "fr", "de", "es", "ja")


def pick(row, code):
    return row[CODES.index(code)]


CATEGORIES = {
    "story": ("Storia", "Histoire", "Handlung", "Historia", "ストーリー"),
    "party": ("Gruppo", "Groupe", "Gruppe", "Grupo", "パーティ"),
    "scorepieces": ("Brani musicali", "Partitions", "Partituren", "Fragmentos de partitura", "スコアピース"),
    "music": ("Musica e piano", "Musique et piano", "Musik und Klavier", "Música y piano", "ミュージックとピアノ"),
    "photos": ("Fotografia", "Photographie", "Fotografie", "Fotografía", "写真撮影"),
    "battle": ("Battaglia", "Combat", "Kampf", "Batalla", "バトル"),
    "costumes": ("Costumi", "Costumes", "Kostüme", "Trajes", "衣装"),
    "encore": ("Encore", "Encore", "Encore", "Encore", "アンコール"),
    "general": ("Viaggio", "Voyage", "Reise", "Viaje", "冒険"),
}

# Home tiles: the view, or "goals:<category>" for the tiles that share a view.
TILES = {
    "overview": ("Panoramica", "Aperçu", "Übersicht", "Resumen", "概要"),
    "timeline": ("Progressi giornalieri", "Progression du jour", "Tagesfortschritt", "Progreso diario", "日ごとの進捗"),
    "goals:story": CATEGORIES["story"],
    "party": CATEGORIES["party"],
    "map": ("Mappe", "Cartes", "Karten", "Mapas", "マップ"),
    "challenges": ("Sessioni di brani musicali", "Sessions de partitions", "Partitur-Sessions",
                   "Sesiones de fragmentos de partitura", "スコアピースセッション"),
    "equipment": ("Equipaggiamento", "Équipement", "Ausrüstung", "Equipo", "装備"),
    "goals:scorepieces": CATEGORIES["scorepieces"],
    "goals:music": ("Musica", "Musique", "Musik", "Música", "ミュージック"),
    "goals:battle": CATEGORIES["battle"],
    "goals:costumes": ("Costumi", "Costumes", "Kostüme", "Trajes", "衣装"),
    "photos": ("Foto", "Photos", "Fotos", "Fotos", "写真"),
    "album": ("Foto di Beat", "Photos de Piccolo", "Beats Fotos", "Fotos de Beat", "ビートの写真"),
    "trophies": ("Trofei", "Trophées", "Trophäen", "Trofeos", "トロフィー"),
    "stats": ("Statistiche", "Statistiques", "Statistiken", "Estadísticas", "統計"),
    "community": ("Comunità", "Communauté", "Community", "Comunidad", "コミュニティ"),
    "settings": ("Impostazioni", "Réglages", "Einstellungen", "Ajustes", "設定"),
}

# Plain strings the PWA shows from the pack's English text (breakdown groups).
TEXT = {
    # The in-game photo album (pack "album" block in tools/gen_pack.py).
    "Beat's photos": TILES["album"],
    "Excellent": ("Eccellente", "Excellente", "Ausgezeichnet", "Excelente", "素晴らしい"),
    "Good": ("Buona", "Bonne", "Gut", "Buena", "良い"),
    "Poor": ("Scarsa", "Médiocre", "Schwach", "Mala", "いまいち"),
    "First play": ("Prima partita", "Première partie", "Erster Durchgang", "Primera partida", "1周目"),
    "Encore": ("Encore", "Encore", "Encore", "Encore", "アンコール"),
    # The session list (tools/gen_maps_pack.py challenges()).
    "Score piece sessions": TILES["challenges"],
    "Score Pieces": CATEGORIES["scorepieces"],
    # The equipment list (tools/gen_maps_pack.py equipment()).
    "Equipment": TILES["equipment"],
    "Weapons": ("Armi", "Armes", "Waffen", "Armas", "武器"),
    "Armor": ("Armature", "Armures", "Rüstungen", "Armaduras", "防具"),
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

PIECES = {  # chapters 1 to 7 are the piano pieces; the Piano Music menu names
    "raindrops": ("La Goccia d'acqua", "Gouttes de pluie", "Regentropfen", "Gotas de lluvia", "雨だれ"),
    "revolution": ("Rivoluzione", "Révolution", "Revolution", "Revolución", "革命"),
    "fantaisie_impromptu": ("Fantaisie-Impromptu", "Fantaisie-Impromptu", "Fantaisie-Impromptu",
                            "Fantasía-Impromptu", "幻想即興曲"),
    "grande_valse_brillante": ("Grande Valse Brillante", "Grande valse brillante", "Grande Valse Brillante",
                               "Gran Vals Brillante", "華麗なる大円舞曲"),
    "nocturne": ("Notturno", "Nocturne", "Nocturne", "Nocturno", "夜想曲"),
    "tristesse": ("Tristesse", "Tristesse", "Tristesse", "Tristeza", "別れの曲"),
    "heroic": ("Eroica", "Héroïque", "Héroïque", "Heroica", "英雄ポロネーズ"),
}
CHAPTER_NAMES = [  # chapter 1..8 (the last is the final chapter)
    *[PIECES[k] for k in ("raindrops", "revolution", "fantaisie_impromptu", "grande_valse_brillante",
                          "nocturne", "tristesse")],
    ("Eroica", "Héroïque", "Héroïque", "Heroica", "英雄"),
    ("Specchio del paradiso", "Miroir du paradis", "Himmelsspiegel", "Espejo celestial", "鏡天花"),
]

# Per language wording. {n}, {name}, {nth} are filled by milestone_text().
W = {
    "it": {
        "chapter": ("Capitolo {n}", "capitolo {n}"), "final": ("Capitolo finale", "capitolo finale"),
        "chapter_title": "{label}: {name}", "chapter_desc": "Raggiungi il {label} ({name}) nella storia.",
        "game_clear": ("Il sipario cala", "Porta la storia fino al suo finale."),
        "joined": ("{name} si unisce al gruppo", "Recluta {name} nel gruppo."),
        "roster": ("L'ensemble al completo", "Recluta tutti i {count} personaggi giocabili."),
        "counts": {10: "dieci", 12: "dodici", 7: "sette"},
        "score_pieces": ("Collezione di brani musicali", "Trova ogni brano musicale nascosto nel mondo."),
        "score_piece": ("Brano musicale {n}", "Trova il brano musicale numero {n} su 32."),
        "piano": ("Piano: {name}", "Sblocca {name} nel menu Musica per piano."),
        "piano_all": ("Sala da concerto", "Sblocca tutti e {count} i brani per piano."),
        "music_event": ("OST: temi degli eventi", "Sblocca ogni brano della scheda Eventi del menu Musica."),
        "music_field": ("OST: temi del campo", "Sblocca ogni brano della scheda Campo del menu Musica."),
        "music_battle": ("OST: temi di battaglia", "Sblocca ogni brano della scheda Battaglia del menu Musica."),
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
        "chapter": ("Chapitre {n}", "chapitre {n}"), "final": ("Dernier chapitre", "dernier chapitre"),
        "chapter_title": "{label} : {name}", "chapter_desc": "Atteindre le {label} ({name}) dans l'histoire.",
        "game_clear": ("Le rideau tombe", "Mener l'histoire jusqu'à sa conclusion."),
        "joined": ("{name} rejoint le groupe", "Recruter {name} dans le groupe."),
        "roster": ("L'ensemble au complet", "Recruter les {count} personnages jouables."),
        "counts": {10: "dix", 12: "douze", 7: "sept"},
        "score_pieces": ("Collection de partitions", "Trouver toutes les partitions cachées dans le monde."),
        "score_piece": ("Partition {n}", "Trouver la partition numéro {n} sur 32."),
        "piano": ("Piano : {name}", "Débloquer {name} dans le menu Piano."),
        "piano_all": ("Salle de récital", "Débloquer les {count} morceaux au piano."),
        "music_event": ("OST : thèmes des scènes", "Débloquer tous les morceaux de l'onglet Événements du menu Musique."),
        "music_field": ("OST : thèmes du terrain", "Débloquer tous les morceaux de l'onglet Terrain du menu Musique."),
        "music_battle": ("OST : thèmes de combat", "Débloquer tous les morceaux de l'onglet Combat du menu Musique."),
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
        "chapter": ("Kapitel {n}", "Kapitel {n}"), "final": ("Letztes Kapitel", "das letzte Kapitel"),
        "chapter_title": "{label}: {name}", "chapter_desc": "Erreiche {label} ({name}) in der Handlung.",
        "game_clear": ("Der Vorhang fällt", "Bring die Geschichte bis zu ihrem Ende."),
        "joined": ("{name} schließt sich der Gruppe an", "Rekrutiere {name} für die Gruppe."),
        "roster": ("Das ganze Ensemble", "Rekrutiere alle {count} spielbaren Charaktere."),
        "counts": {10: "zehn", 12: "zwölf", 7: "sieben"},
        "score_pieces": ("Partitursammlung", "Finde alle in der Welt versteckten Partiturteile."),
        "score_piece": ("Partitur {n}", "Finde Partitur Nummer {n} von 32."),
        "piano": ("Klavier: {name}", "Schalte {name} im Menü Klaviermusik frei."),
        "piano_all": ("Konzertsaal", "Schalte alle {count} Klavierstücke frei."),
        "music_event": ("OST: Event-Themen", "Schalte jedes Stück auf dem Reiter Event im Musikmenü frei."),
        "music_field": ("OST: Themen unterwegs", "Schalte jedes Stück auf dem Reiter Unterwegs im Musikmenü frei."),
        "music_battle": ("OST: Kampfthemen", "Schalte jedes Stück auf dem Reiter Kampf im Musikmenü frei."),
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
        "chapter": ("Capítulo {n}", "capítulo {n}"), "final": ("Capítulo final", "capítulo final"),
        "chapter_title": "{label}: {name}", "chapter_desc": "Llega al {label} ({name}) de la historia.",
        "game_clear": ("Cae el telón", "Lleva la historia hasta su final."),
        "joined": ("{name} se une al grupo", "Recluta a {name} para el grupo."),
        "roster": ("El conjunto completo", "Recluta a los {count} personajes jugables."),
        "counts": {10: "diez", 12: "doce", 7: "siete"},
        "score_pieces": ("Colección de partituras", "Encuentra todos los fragmentos de partitura escondidos por el mundo."),
        "score_piece": ("Fragmento de partitura {n}", "Encuentra el fragmento de partitura número {n} de 32."),
        "piano": ("Piano: {name}", "Desbloquea {name} en el menú Música piano."),
        "piano_all": ("Sala de recitales", "Desbloquea las {count} piezas de piano."),
        "music_event": ("OST: temas de eventos", "Desbloquea todas las pistas de la pestaña Eventos del menú Música."),
        "music_field": ("OST: temas de campo", "Desbloquea todas las pistas de la pestaña Campo del menú Música."),
        "music_battle": ("OST: temas de batalla", "Desbloquea todas las pistas de la pestaña Batalla del menú Música."),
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
        "chapter": ("第{n}章", "第{n}章"), "final": ("最終章", "最終章"),
        "chapter_title": "{label}：{name}", "chapter_desc": "ストーリーで{label}「{name}」に到達する。",
        "game_clear": ("幕が下りる", "ストーリーを最後まで見届ける。"),
        "joined": ("{name}が仲間になる", "{name}をパーティに加える。"),
        "roster": ("全員集合", "プレイアブルキャラクター{count}人全員を仲間にする。"),
        "counts": {10: "10", 12: "12", 7: "7"},
        "score_pieces": ("スコアピースコレクション", "世界に隠されたスコアピースをすべて見つける。"),
        "score_piece": ("スコアピース{n}", "全32個のうち{n}番のスコアピースを見つける。"),
        "piano": ("ピアノ曲：{name}", "ピアノ曲メニューで「{name}」を解放する。"),
        "piano_all": ("リサイタルホール", "ピアノ曲{count}曲をすべて解放する。"),
        "music_event": ("OST：イベントテーマ", "ミュージックメニューのイベントタブの全曲を解放する。"),
        "music_field": ("OST：フィールドテーマ", "ミュージックメニューのフィールドタブの全曲を解放する。"),
        "music_battle": ("OST：バトルテーマ", "ミュージックメニューのバトルタブの全曲を解放する。"),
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

SIMPLE = ("game_clear", "score_pieces", "piano_all", "music_event", "music_field", "music_battle",
          "first_battle", "first_victory", "battles_won_100", "first_harmony_chain", "first_parry",
          "first_critical", "first_counterattack", "photo_best", "encore_1", "encore_3")


def milestone_text(code, mid, pieces, characters, roster_count=None):
    """(title, description) of a milestone id in a language, or None if the id
    has no translation. `pieces` and `characters` list the ids gen_pack knows."""
    w = W[code]
    if mid.startswith("chapter_"):
        n = int(mid[8:])
        key = "final" if n == 8 else "chapter"
        title_label, desc_label = (s.format(n=n) for s in w[key])
        name = pick(CHAPTER_NAMES[n - 1], code)
        return (w["chapter_title"].format(label=title_label, name=name),
                w["chapter_desc"].format(label=desc_label, name=name))
    if mid in SIMPLE and mid in w:
        t = w[mid]
        if mid == "piano_all":
            return t[0], t[1].format(count=w["counts"][7])
        return t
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
    if mid.startswith("piano_") and mid[6:] in pieces:
        name = pick(PIECES[mid[6:]], code)
        return w["piano"][0].format(name=name), w["piano"][1].format(name=name)
    return None
