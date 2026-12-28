# SPDX-License-Identifier: GPL-3.0-or-later
"""Display labels based on the public FIT 21.223 sport and sub_sport enumerations.
Numeric IDs are protocol facts; labels are independently authored translations.
Sport 60 is the device-specific Health Snapshot identifier (community verified).
"""
def _table(rows):
    return {int(code): (en, de) for code, en, de in
            (line.split("|") for line in rows.strip().splitlines())}

SPORTS = _table("""
0|Activity|Aktivität
1|Running|Laufen
2|Cycling|Radfahren
3|Transition|Wechsel
4|Fitness equipment|Fitnessgerät
5|Swimming|Schwimmen
6|Basketball|Basketball
7|Soccer|Fußball
8|Tennis|Tennis
9|American football|American Football
10|Training|Training
11|Walking|Gehen
12|Cross-country skiing|Skilanglauf
13|Alpine skiing|Ski alpin
14|Snowboarding|Snowboarden
15|Rowing|Rudern
16|Mountaineering|Bergsteigen
17|Hiking|Wandern
18|Multisport|Multisport
19|Paddling|Paddeln
20|Flying|Fliegen
21|E-biking|E-Bike
22|Motorcycling|Motorradfahren
23|Boating|Bootfahren
24|Driving|Autofahren
25|Golf|Golf
26|Hang gliding|Drachenfliegen
27|Horse riding|Reiten
28|Hunting|Jagd
29|Fishing|Angeln
30|Inline skating|Inlineskaten
31|Rock climbing|Felsklettern
32|Sailing|Segeln
33|Ice skating|Eislaufen
34|Skydiving|Fallschirmspringen
35|Snowshoeing|Schneeschuhwandern
36|Snowmobiling|Schneemobil
37|Stand-up paddling|Stand-up-Paddeln
38|Surfing|Surfen
39|Wakeboarding|Wakeboarden
40|Water skiing|Wasserski
41|Kayaking|Kajakfahren
42|Rafting|Rafting
43|Windsurfing|Windsurfen
44|Kitesurfing|Kitesurfen
45|Tactical|Taktik
46|Jumpmaster|Jumpmaster
47|Boxing|Boxen
48|Floor climbing|Treppensteigen
49|Baseball|Baseball
53|Diving|Tauchen
56|Shooting|Schießsport
58|Winter sport|Wintersport
59|Grinding|Grinding
60|Health Snapshot|Health Snapshot
62|HIIT|HIIT
63|Video gaming|Videospiele
64|Racket sport|Rückschlagsport
65|Wheelchair walking|Rollstuhlfahren (Gehtempo)
66|Wheelchair running|Rollstuhlfahren (Lauftempo)
67|Meditation|Meditation
68|Para sport|Parasport
69|Disc golf|Discgolf
70|Team sport|Mannschaftssport
71|Cricket|Cricket
72|Rugby|Rugby
73|Hockey|Hockey
74|Lacrosse|Lacrosse
75|Volleyball|Volleyball
76|Water tubing|Wasserreifen
77|Wakesurfing|Wakesurfen
78|Water sport|Wassersport
79|Archery|Bogenschießen
80|Mixed martial arts|Mixed Martial Arts
81|Motor sports|Motorsport
82|Snorkeling|Schnorcheln
83|Dance|Tanzen
84|Jump rope|Seilspringen
85|Pool apnea|Apnoetauchen im Becken
86|Mobility|Mobilitätstraining
87|Geocaching|Geocaching
88|Canoeing|Kanufahren
""")
SUBSPORTS = _table("""
1|Treadmill|Laufband
2|Street running|Straßenlauf
3|Trail running|Trailrunning
4|Track running|Bahnlauf
5|Spinning|Spinning
6|Indoor cycling|Indoor-Radfahren
7|Road cycling|Rennradfahren
8|Mountain biking|Mountainbiken
9|Downhill cycling|Downhill-Radfahren
10|Recumbent cycling|Liegeradfahren
11|Cyclocross|Cyclocross
12|Handcycling|Handbike
13|Track cycling|Bahnradfahren
14|Indoor rowing|Indoor-Rudern
15|Elliptical|Crosstrainer
16|Stair climbing|Treppensteigen
17|Pool swimming|Beckenschwimmen
18|Open-water swimming|Freiwasserschwimmen
19|Flexibility training|Beweglichkeitstraining
20|Strength training|Krafttraining
21|Warm-up|Aufwärmen
22|Match|Wettkampf
23|Practice|Übung
24|Challenge|Herausforderung
25|Indoor skiing|Indoor-Skifahren
26|Cardio training|Cardiotraining
27|Indoor walking|Indoor-Gehen
28|E-bike fitness|E-Bike-Fitness
29|BMX|BMX
30|Casual walking|Spaziergang
31|Speed walking|Schnelles Gehen
32|Bike-to-run transition|Wechsel Rad–Lauf
33|Run-to-bike transition|Wechsel Lauf–Rad
34|Swim-to-bike transition|Wechsel Schwimmen–Rad
35|ATV|Quadfahren
36|Motocross|Motocross
37|Backcountry skiing or snowboarding|Skitour / Snowboardtour
38|Resort skiing or snowboarding|Pistenski / Snowboard
39|Drone flying|Drohnenflug
40|Wingsuit flying|Wingsuit-Flug
41|Whitewater paddling|Wildwasserpaddeln
42|Skate skiing|Skating-Skilanglauf
43|Yoga|Yoga
44|Pilates|Pilates
45|Indoor running|Indoor-Laufen
46|Gravel cycling|Gravelbike
47|E-mountain biking|E-Mountainbike
48|Cycling commute|Radpendeln
49|Mixed-surface cycling|Radfahren auf gemischtem Untergrund
50|Navigation|Navigation
51|Track me|Streckenaufzeichnung
52|Map|Karte
53|Single-gas diving|Eingastauchen
54|Multi-gas diving|Mehrgastauchen
55|Gauge diving|Tiefenmessermodus
56|Apnea diving|Apnoetauchen
57|Apnea hunting|Apnoejagd
58|Virtual activity|Virtuelle Aktivität
59|Obstacle race|Hindernislauf
62|Breathwork|Atemtraining
63|CCR diving|Kreislaufgerätetauchen
65|Sailing race|Segelregatta
66|Expedition|Expedition
67|Ultrarunning|Ultralauf
68|Indoor climbing|Hallenklettern
69|Bouldering|Bouldern
70|HIIT|HIIT
71|Indoor grinding|Indoor-Grinding
72|Hunting with dogs|Jagd mit Hunden
73|AMRAP|AMRAP
74|EMOM|EMOM
75|Tabata|Tabata
77|Esports|E-Sport
78|Triathlon|Triathlon
79|Duathlon|Duathlon
80|Brick training|Koppeltraining
81|Swimrun|Swimrun
82|Adventure race|Abenteuerrennen
83|Trucker workout|Lkw-Fahrer-Training
84|Pickleball|Pickleball
85|Padel|Padel
86|Indoor wheelchair walking|Indoor-Rollstuhl (Gehtempo)
87|Indoor wheelchair running|Indoor-Rollstuhl (Lauftempo)
88|Indoor handcycling|Indoor-Handbike
90|Field hockey|Feldhockey
91|Ice hockey|Eishockey
92|Ultimate frisbee|Ultimate Frisbee
93|Platform tennis|Platform Tennis
94|Squash|Squash
95|Badminton|Badminton
96|Racquetball|Racquetball
97|Table tennis|Tischtennis
98|Overlanding|Overlanding
99|Trolling motor|Elektro-Außenborder
110|Canopy flight|Fallschirmflug
111|Paragliding|Gleitschirmfliegen
112|Paramotoring|Motorschirmfliegen
113|Pressurized flight|Flug mit Druckkabine
114|Flight navigation|Flugnavigation
115|Flight timer|Flugzeit
116|Flight altimeter|Flughöhenmesser
117|Flight weather|Flugwetter
118|VFR flight|Sichtflug
119|IFR flight|Instrumentenflug
121|Dynamic apnea|Streckentauchen
123|Enduro cycling|Enduro-Radfahren
124|Rucking|Wandern mit Zusatzgewicht
125|Rally|Rallye
126|Pool triathlon|Schwimmbad-Triathlon
127|E-bike enduro|E-Bike-Enduro
147|Station|Trainingsstation
""")

def labels(sport, sub_sport=None, profile_name=None):
    if sport==60:
        return SPORTS[60]
    if profile_name:
        return profile_name, profile_name
    if sub_sport in SUBSPORTS:
        return SUBSPORTS[sub_sport]
    if sport in SPORTS:
        return SPORTS[sport]
    if sport is None:
        return SPORTS[0]
    return f"Unknown sport ({sport})", f"Unbekannte Sportart ({sport})"
