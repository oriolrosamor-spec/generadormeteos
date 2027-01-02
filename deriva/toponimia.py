"""Cómo se nombran los sitios al hablar: los puertos principales del Mediterráneo occidental, con sus nombres en castellano, y las costas enteras («Francia», «la península»).

Posición aproximada de la bocana, a 2 o 3 mn: para situar una salida o una llegada, no para navegar. Lo demás sale del Nomenclátor del IGN y de GeoNames.
"""
from functools import lru_cache

from .geo import texto_posicion

# nombre | otras maneras de decirlo | lat | lon
_PUERTOS = """
Portbou||42.43|3.17;Llançà|llansa|42.37|3.16;Roses|rosas|42.25|3.18;L'Estartit|estartit|42.05|3.21;Palamós||41.84|3.12;Sant Feliu de Guíxols|san feliu|41.77|3.03;Blanes||41.67|2.80;Arenys de Mar|arenys|41.57|2.55;Mataró||41.53|2.45
Barcelona|bcn|41.34|2.17;Port Ginesta||41.26|1.92;Sitges||41.23|1.82;Vilanova i la Geltrú|vilanova|41.21|1.73;Tarragona||41.09|1.23;Salou||41.07|1.13;Cambrils||41.06|1.06;L'Ametlla de Mar||40.88|0.80;Sant Carles de la Ràpita|san carlos de la rapita|40.61|0.60
Vinaròs|vinaroz|40.46|0.48;Peñíscola||40.35|0.40;Castellón|castello de la plana|39.96|0.03;Borriana|burriana|39.85|-0.07;Sagunto|sagunt|39.64|-0.21;Valencia||39.43|-0.30;Cullera||39.15|-0.23;Gandia|gandia|38.99|-0.14;Oliva||38.93|-0.10
Dénia||38.85|0.12;Jávea|xabia|38.79|0.19;Moraira||38.68|0.14;Calpe|calp|38.64|0.07;Altea||38.59|-0.05;Benidorm||38.53|-0.13;Villajoyosa|vila joiosa|38.50|-0.22;Alicante|alacant|38.33|-0.48;Santa Pola||38.19|-0.56;Torrevieja||37.97|-0.68
San Pedro del Pinatar||37.82|-0.75;Cabo de Palos||37.63|-0.69;Cartagena||37.58|-0.98;Mazarrón|puerto de mazarron|37.56|-1.26;Águilas||37.40|-1.58;Garrucha||37.18|-1.82;Carboneras||36.99|-1.89;Cabo de Gata||36.72|-2.19;Almería||36.83|-2.47;Roquetas de Mar|roquetas|36.76|-2.60
Adra||36.74|-3.02;Motril||36.71|-3.52;Málaga||36.71|-4.41;Benalmádena||36.60|-4.51;Fuengirola||36.54|-4.61;Marbella||36.50|-4.89;Estepona||36.41|-5.16;Sotogrande||36.29|-5.27;La Línea|linea de la concepcion|36.16|-5.36;Algeciras||36.12|-5.43;Tarifa||36.00|-5.61
Barbate||36.18|-5.93;Cádiz||36.54|-6.28;Huelva||37.11|-6.85;Ceuta||35.90|-5.32;Melilla||35.29|-2.93;Gibraltar|penon de gibraltar|36.14|-5.37
Cala d'Or|porto petro|39.37|3.23;Puerto de Ibiza|ibiza ciudad,puerto de eivissa|38.905|1.447;San Antonio|sant antoni de portmany,san antonio abad,san antoni|38.98|1.30;s'Arenal|arenal|39.50|2.75;Ses Illes Columbrets|columbretes,islas columbretes|39.90|0.69
Port-Vendres|port vendres|42.52|3.12;Argelès|argeles sur mer|42.54|3.05;Canet|canet en roussillon|42.70|3.04;Gruissan||43.10|3.11;Cap d'Agde|agde|43.27|3.51;Sète|sete|43.40|3.70;La Grande-Motte|grande motte|43.55|4.08;Port Camargue||43.52|4.13
Marsella|marseille|43.29|5.35;Cassis||43.21|5.54;La Ciotat|ciotat|43.17|5.61;Bandol||43.13|5.75;Tolón|toulon|43.11|5.93;Hyères|hyeres|43.08|6.16;Saint-Tropez|st tropez|43.28|6.63;Saint-Raphaël|st raphael,san rafael de francia|43.42|6.76;Cannes||43.55|7.02;Antibes||43.59|7.13;Niza|nice|43.69|7.29;Villefranche-sur-Mer|villefranche|43.69|7.315;Mónaco|monaco|43.73|7.43;Menton||43.78|7.51
Bastia||42.70|9.46;Calvi||42.57|8.76;Ajaccio||41.92|8.74;Bonifacio||41.39|9.16;Porto-Vecchio||41.59|9.29
San Remo|sanremo|43.82|7.79;Savona||44.31|8.49;Génova|genoa|44.39|8.92;La Spezia|spezia|44.07|9.85;Livorno|liorna|43.55|10.29;Civitavecchia||42.09|11.78;Nápoles|napoli|40.83|14.27;Cagliari|caller|39.20|9.11;Carloforte||39.15|8.31;Alghero|alguer|40.56|8.31;Porto Torres||40.84|8.40;Olbia||40.92|9.53;Trapani||38.01|12.51;Palermo||38.13|13.37
Tánger|tangier,tanger med|35.79|-5.80;Larache||35.20|-6.16;Alhucemas|al hoceima|35.25|-3.92;Nador|beni ansar|35.28|-2.92;Saidia||35.11|-2.29;M'diq|mdiq,rincon|35.68|-5.31
Túnez|tunis,la goulette,la goleta|36.81|10.31;Bizerta|bizerte|37.28|9.89;Tabarka||36.96|8.76;La Valeta|valletta,malta|35.90|14.52;Portimão|portimao|37.11|-8.53
Argel|algiers,alger|36.78|3.08;Orán|oran|35.71|-0.64;Mostaganem||35.94|0.07;Ténès|tenes|36.52|1.31;Cherchell||36.61|2.19;Tipasa|tipaza|36.60|2.45;Bugía|bejaia|36.75|5.10;Skikda||36.89|6.91;Annaba||36.90|7.77;Ghazaouet||35.11|-1.86;Béni Saf|beni saf|35.31|-1.38
"""

# Los de casa: mandan sobre cualquier otro sitio que se llame igual.
_BALEARES = """
Ciutadella|ciudadela,ciutadella de menorca,ciudadela de menorca|40.00081|3.83534;Maó|mahon,puerto de mahon,port de mao|39.875|4.300;Fornells||40.05487|4.12947;Port d'Addaia|addaya,addaia|40.0089|4.19743;Es Grau|grau|39.950|4.270;Cala Galdana|galdana|39.93711|3.96319;Cala en Porter||39.87048|4.13558
Palma|palma de mallorca,lonja marina charter,la lonja,moll vell|39.560|2.635;Club de Mar|club de mar mallorca|39.552|2.628;Can Barbarà|can barbara|39.556|2.622;Cala Nova|calanova|39.549|2.600;Portitxol|portixol|39.560|2.668;s'Arenal|arenal,el arenal|39.500|2.750;Cala Gamba||39.54633|2.69672;Can Pastilla||39.53635|2.71307
Puerto Portals|port portals,portals,portals nous|39.530|2.566;Palmanova||39.52141|2.53412;Port Adriano|el toro|39.48932|2.4779;Santa Ponça|santa ponsa|39.50626|2.46674;Peguera|paguera|39.53793|2.44701;Camp de Mar||39.54012|2.41825;Port d'Andratx|andratx,andraitx,puerto de andratx|39.54377|2.38988;Sant Elm|san telmo|39.58013|2.35179
Sóller|port de soller|39.796|2.692;Cala Sant Vicenç|cala san vicente de mallorca|39.91924|3.05507;Port de Pollença|pollensa,pollenca,puerto de pollensa|39.90594|3.08015;Bonaire|cocodrilo|39.86469|3.14958;Alcúdia|alcudia,alcudiamar,puerto de alcudia|39.837|3.138;Can Picafort||39.76432|3.15685;Colònia de Sant Pere|colonia de san pedro|39.7372|3.27882
Cala Ratjada|cala rajada|39.70947|3.4621;Cala Bona||39.61383|3.38994;Porto Cristo|portocristo|39.54369|3.33444;Portocolom|porto colom|39.41715|3.25525;Cala d'Or||39.37317|3.22698;Portopetro|porto petro|39.36119|3.20811;Cala Figuera de Santanyí||39.3303|3.16888;Colònia de Sant Jordi|colonia san jordi,la colonia|39.31826|2.99195;Sa Ràpita|la rapita,rapita|39.36569|2.9419;s'Estanyol|estanyol|39.360|2.920
Cabrera|isla de cabrera,puerto de cabrera|39.13812|2.9455;Marina Botafoch|botafoch,botafoc,ibiza nueva|38.912|1.448;Marina Ibiza|ibiza magna|38.912|1.442;Santa Eulalia|santa eularia,santa eulalia del rio,santa eularia des riu|38.983|1.540;San Antonio|sant antoni,sant antoni de portmany,san antonio abad,portmany|38.980|1.300;Portinatx||39.10952|1.51876;Cala Sant Vicent||39.07546|1.59817
La Savina|savina,sabina,la sabina,puerto de la savina|38.73492|1.41528;Es Caló|calo de sant agusti|38.67665|1.5173;s'Espalmador|espalmador|38.7879|1.42511;Cala Saona||38.69348|1.38867
"""

# nombre | maneras de decirlo | puntos de su costa, de punta a punta | lo mismo como destino: nombre de cada tramo
_COSTAS = {
    "Mediterráneo francés": ("francia,mediterraneo frances,med frances,costa francesa,sur de francia,costa mediterranea francesa,el sur de francia,aguas francesas",
                             ((42.45, 3.17), (43.28, 3.50), (43.40, 3.70), (43.50, 4.10), (43.29, 5.33), (43.08, 5.92), (43.22, 6.70), (43.77, 7.50))),
    "Golfo de León": ("golfo de leon,leon,languedoc,rosellon", ((42.45, 3.17), (43.28, 3.50), (43.40, 3.70), (43.50, 4.10), (43.29, 5.33))),
    "Costa Azul": ("costa azul,cote d'azur,cote azur,provenza", ((43.08, 5.92), (43.22, 6.70), (43.55, 7.02), (43.77, 7.50))),
    "Córcega": ("corcega,corse,corsica", ((43.00, 9.35), (42.57, 8.76), (41.92, 8.70), (41.39, 9.15))),
    "Cerdeña": ("cerdena,sardinia,sardegna", ((40.95, 8.20), (40.56, 8.25), (39.85, 8.40), (39.15, 8.25), (38.87, 8.65), (39.20, 9.11))),
    "Sicilia": ("sicilia,sicily", ((37.65, 12.55), (38.03, 12.48), (38.14, 13.37))),
    "Liguria": ("liguria,costa ligur", ((43.79, 7.60), (44.31, 8.50), (44.40, 8.92), (44.05, 9.85))),
    "Italia": ("italia,costa italiana,italy", ((43.79, 7.60), (44.39, 8.92), (43.55, 10.29), (42.09, 11.76), (40.80, 14.20))),
    "Península": ("peninsula,la peninsula,peninsula iberica,costa peninsular,levante peninsular", ((42.30, 3.30), (41.34, 2.20), (40.60, 0.75), (39.43, -0.28), (38.75, 0.25), (37.62, -0.67), (36.72, -2.19))),
    "Costa Brava": ("costa brava", ((42.43, 3.18), (41.97, 3.22), (41.67, 2.82))),
    "Cataluña": ("cataluna,catalunya,costa catalana", ((42.43, 3.18), (41.67, 2.82), (41.34, 2.20), (41.08, 1.24), (40.55, 0.55))),
    "Comunidad Valenciana": ("comunidad valenciana,costa valenciana,levante,costa levantina", ((40.46, 0.50), (39.96, 0.05), (39.43, -0.28), (38.75, 0.25), (38.33, -0.46), (37.90, -0.70))),
    "Costa Blanca": ("costa blanca", ((38.87, 0.12), (38.75, 0.25), (38.53, -0.12), (38.33, -0.46), (37.90, -0.70))),
    "Murcia": ("murcia,costa murciana", ((37.82, -0.74), (37.62, -0.67), (37.57, -0.98), (37.38, -1.60))),
    "Costa del Sol": ("costa del sol,andalucia,costa andaluza", ((36.72, -3.52), (36.70, -4.41), (36.48, -4.90), (36.14, -5.34))),
    "Estrecho de Gibraltar": ("estrecho,el estrecho,estrecho de gibraltar,atlantico,cadiz por el estrecho", ((36.10, -5.34), (35.93, -5.33))),
    "Marruecos": ("marruecos,costa marroqui,morocco", ((35.11, -2.25), (35.30, -2.92), (35.26, -3.92), (35.60, -5.25), (35.80, -5.75))),
    "Argelia": ("argelia,costa argelina,algeria", ((35.11, -1.86), (35.72, -0.65), (36.52, 1.31), (36.61, 2.19), (36.80, 3.05), (36.92, 3.91), (36.83, 5.77), (36.92, 7.77))),
    "Argelia oeste": ("oeste de argelia,zona de oran,oranesado", ((35.11, -1.86), (35.72, -0.65), (35.94, 0.07))),
    "Argelia centro": ("centro de argelia,zona de argel", ((36.60, 2.45), (36.80, 3.05), (36.92, 3.91))),
    "Argelia este": ("este de argelia", ((36.92, 3.91), (36.83, 5.77), (36.92, 7.77))),
    "Túnez (costa)": ("costa tunecina,tunisia", ((36.96, 8.76), (37.33, 9.87), (37.05, 11.05))),
}
# «a Mallorca» sin decir puerto, viniendo del norte o de poniente: los puertos a los que se va. Viniendo de Argelia, `hipotesis.DESTINOS`.
_ISLAS = {
    "Puertos de Mallorca": ("puertos de mallorca", (("Sóller", 39.80, 2.69), ("Andratx", 39.54, 2.38), ("Palma", 39.55, 2.63), ("Pollença y Alcúdia", 39.84, 3.14), ("Cala Ratjada", 39.71, 3.46), ("Portocolom y Cala d'Or", 39.39, 3.25))),
    "Puertos de Menorca": ("puertos de menorca", (("Ciutadella", 39.99, 3.82), ("Fornells", 40.06, 4.13), ("Maó", 39.87, 4.31))),
    "Puertos de Ibiza": ("puertos de ibiza,puertos de eivissa", (("San Antonio", 38.98, 1.30), ("Ibiza", 38.90, 1.45), ("Santa Eulalia", 38.98, 1.54))),
    "Puertos de Formentera": ("puertos de formentera", (("La Savina", 38.74, 1.42),)),
    "Baleares": ("baleares,balears,las baleares,islas baleares,las islas", (("Sóller y Andratx", 39.68, 2.45), ("Palma", 39.55, 2.63), ("Alcúdia", 39.84, 3.14), ("Ciutadella", 39.99, 3.82), ("Maó", 39.87, 4.31), ("Ibiza", 38.90, 1.45), ("San Antonio", 38.98, 1.30))),
}


def _clave(t):
    from .hipotesis import clave
    return clave(t)


@lru_cache(maxsize=1)
def _puertos():
    d = {}
    for x in (_PUERTOS + _BALEARES).replace("\n", ";").split(";"):
        if x.strip():
            nombre, otros, lat, lon = x.split("|")
            for n in (nombre, *filter(None, otros.split(","))):
                d[_clave(n)] = (nombre, float(lat), float(lon))
    return d


# Se llaman igual que un paraje de Baleares, pero en una travesía se piensa en el puerto.
MANDAN = {("genova",), ("oliva",), ("vilanova",)}


def manda(texto):
    """Si ese nombre, a secas o con «puerto de», es un puerto balear o uno de los que se confunden con un paraje."""
    k = _clave(texto)
    return k in MANDAN or any(x in _de_casa() for x in (k, k[1:] if k[:1] in (("port",), ("badia",)) else k))


@lru_cache(maxsize=1)
def _de_casa():
    return {_clave(n) for x in _BALEARES.replace("\n", ";").split(";") if x.strip() for n in (x.split("|")[0], *x.split("|")[1].split(",")) if n.strip()}


def nombres():
    """Todos los nombres de los puertos, para corregir erratas."""
    return [n for x in (_PUERTOS + _BALEARES).replace("\n", ";").split(";") if x.strip() for n in (x.split("|")[0], *x.split("|")[1].split(",")) if n]


def puerto(texto):
    """(nombre, lat, lon) de un puerto principal por cualquiera de sus nombres; None si no lo es."""
    k = _clave(texto)
    return _puertos().get(k) or (_puertos().get(k[1:]) if k[:1] in (("port",), ("badia",)) else None)


@lru_cache(maxsize=1)
def _regiones():
    d = {}
    for nombre, (otros, puntos) in _COSTAS.items():
        d |= {_clave(x): (nombre, puntos, None) for x in (nombre, *otros.split(","))}
    for nombre, (otros, puertos) in _ISLAS.items():
        d |= {_clave(x): (nombre, tuple((la, lo) for _, la, lo in puertos), puertos) for x in (nombre, *otros.split(","))}
    return d


def region(texto):
    """{nombre, costa: [puntos], destinos: [{nombre, puntos}]} de una costa entera; None si no lo es. Como salida vale toda; como destino, cada tramo por igual."""
    k = _clave(texto)
    r = _regiones().get(k) or (_regiones().get(k[1:]) if k[:1] == ("costa",) else None)
    if not r:
        return None
    nombre, puntos, puertos = r
    p = lambda la, lo: {"lat": la, "lon": lo, "texto": texto_posicion(la, lo)}
    trozos = [(n, [p(la, lo)]) for n, la, lo in puertos] if puertos else [(_trozo(a, b), [p(*a), p(*b)]) for a, b in zip(puntos, puntos[1:])]
    return {"nombre": nombre, "costa": None if puertos else [p(*x) for x in puntos], "destinos": [{"nombre": n, "puntos": x} for n, x in trozos]}


def _trozo(a, b):
    """«De Barcelona a Valencia»: por los puertos más próximos a las dos puntas."""
    cerca = lambda q: min(_puertos().values(), key=lambda x: (x[1] - q[0]) ** 2 + ((x[2] - q[1]) * 0.77) ** 2)[0]
    return f"{cerca(a)} a {cerca(b)}"
