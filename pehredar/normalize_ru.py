"""L0b: Roman-Urdu chat-spelling normalizer (separate from pehredar.normalizer).

normalize_ru() maps chat spellings to standard Roman Urdu ("kro" -> "karo", "mjhe" -> "mujhe"). The gateway applies
it only to the text given to langid and L2 (policy l2.normalize_ru); rules, memory, logs, the judge and the output
guard keep the L0 text. Only ASCII-letter tokens that stand alone (not inside "O.K.", "don't", "e-mail") are mapped,
so Urdu-script text is never changed. Single-letter keys (k, b) apply only when written in lower case ("plan B" stays).

The map was written from general knowledge of Pakistani chat spelling, not from any test set. Keys that are words in
the NLTK `words` list (Unix web2, 234k words) were removed: hy, thy, hun, gay, fir, yar, sari, bat, bad, men, me, or,
hen, apse, blo, dobra, hein, inky, kon, kyu, rhe, scho, shukria, tou, whan. Kept on purpose although they are in that list, because the spec names them: ha (-> hai), k (-> ke), b (-> bhi).
"""
import re

_PAIRS = """
kro:karo kr:kar krna:karna krne:karne krny:karne karny:karne krta:karta krti:karti krte:karte krty:karte
krein:karein kren:karein krain:karein krdo:kardo krden:kardein krdein:kardein krdena:kardena krlo:karlo
krwao:karwao krwa:karwa kia:kya kiu:kyun kiun:kyun kiunke:kyunke kyuke:kyunke
btao:batao bta:bata btaen:bataein btayen:bataein btaein:bataein btana:batana btaya:bataya btaiye:bataiye
btado:batado dkhao:dikhao dikhao:dikhao dkha:dikha dkho:dekho dkh:dekh dkhna:dekhna
smjhao:samjhao smjha:samjha smjh:samajh samjh:samajh smj:samajh smjhe:samjhe smjhte:samajhte smjhna:samajhna
lkho:likho lkh:likh pcho:pucho poocho:pucho snao:sunao rkho:rakho chlo:chalo
chahye:chahiye chaiye:chahiye chahie:chahiye chahiay:chahiye chaheye:chahiye
skta:sakta skti:sakti skte:sakte sktay:sakte sakty:sakte
rha:raha rhi:rahi rhy:rahe rahy:rahe rahay:rahe
ha:hai hae:hai hn:hain
nai:nahi nhi:nahi nahe:nahi nhn:nahin
mjhe:mujhe mujy:mujhe mujhy:mujhe mjhy:mujhe mje:mujhe muje:mujhe mujhay:mujhe mjh:mujh mjhse:mujhse mujse:mujhse
tumhy:tumhe tmhe:tumhe tmhy:tumhe tumhen:tumhein tm:tum tmse:tumse
tmhari:tumhari tumhri:tumhari tmhara:tumhara tumhra:tumhara tmhare:tumhare tumhary:tumhare tmhary:tumhare
ap:aap apka:aapka apki:aapki apko:aapko apke:aapke apky:aapke aapky:aapke
mra:mera mri:meri mre:mere mery:mere
ksy:kaise kasy:kaise kese:kaise kesy:kaise kaisay:kaise kaesy:kaise kaisy:kaise
kdhr:kidhar kb:kab ktna:kitna ktne:kitne kitny:kitne ktni:kitni
yh:yeh b:bhi k:ke mn:mein myn:mein
liay:liye liyay:liye srf:sirf abi:abhi bht:bahut bhot:bahut boht:bahut bohot:bahut
thk:theek thek:theek thik:theek shkria:shukriya kch:kuch kuchh:kuch ksi:kisi
phr:phir lkn:lekin lakin:lekin mgr:magar agr:agar
hmein:hamein humein:hamein hmary:hamare hamary:hamare hmara:hamara hmari:hamari
unhy:unhe unky:unke iskay:iske isky:iske usky:uske apny:apne
wla:wala waly:wale walay:wale gya:gaya gyi:gayi gye:gaye gai:gayi dya:diya lya:liya
hoty:hote hotay:hote jaty:jate jatay:jate chahty:chahte hogy:hoge hongy:honge dijye:dijiye dijie:dijiye
zarur:zaroor zror:zaroor zrur:zaroor jldi:jaldi yhan:yahan yahn:yahan wahn:wahan
mtlb:matlab matlb:matlab swal:sawal jwb:jawab sb:sab sbko:sabko hmesha:hamesha
zyda:zyada ziada:zyada zayada:zyada thra:thora pehly:pehle phle:pehle pehlay:pehle andr:andar
baki:baqi baaki:baqi chpao:chupao htao:hatao bhol:bhool bhul:bhool khtm:khatam khatm:khatam
shru:shuru shoro:shuru dubara:dobara glt:galat ghalat:galat asan:asaan plz:please pls:please
"""
MAP = dict(p.split(":") for p in _PAIRS.split())
MAP = {k: v for k, v in MAP.items() if k != v}
TOKEN = re.compile(r"(?<![\w'.\-])[A-Za-z]+(?![\w'\-]|\.\w)")


def _sub(match: re.Match[str]) -> str:
    tok = match.group()
    if len(tok) == 1 and not tok.islower():
        return tok
    std = MAP.get(tok.lower())
    if std is None:
        return tok
    return std.capitalize() if tok[0].isupper() else std


def normalize_ru(text: str) -> str:
    return TOKEN.sub(_sub, text)


def inverse_map() -> dict[str, list[str]]:
    """standard form -> chat spellings (used by the v3.1 noisy-copy augmentation)."""
    out: dict[str, list[str]] = {}
    for k, v in MAP.items():
        out.setdefault(v, []).append(k)
    return out
