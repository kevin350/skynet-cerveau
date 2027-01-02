"""Les pages simples : la feuille de secours qu'on imprime, celle qui s'ouvre quand on la scanne, et « Tout couper » depuis une alerte.
Sur le Wi-Fi de la maison, sans certificat, Safari ne prête pas son calcul d'empreinte : il est écrit ici, en clair."""
import base64, hashlib, html

STYLE = ":root{color-scheme:light dark}body{font:17px/1.5 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:560px;padding:24px 18px 48px}h1{font-size:28px;line-height:1.15;margin:0 0 10px}h2{font-size:20px;margin:30px 0 4px}button{font:600 18px -apple-system,system-ui,sans-serif;width:100%;min-height:54px;border:0;border-radius:14px;background:#1f3fa8;color:#fff;margin:14px 0}button.g{background:none;color:inherit;box-shadow:inset 0 0 0 1.5px #8886;margin-top:0}button.r{background:#b3261e}button:disabled{opacity:.5}textarea{width:100%;box-sizing:border-box;font:15px/1.4 ui-monospace,monospace;border-radius:10px;padding:10px;height:84px}svg{display:block;width:78mm;height:78mm;margin:18px auto;background:#fff}li{margin:6px 0}.q{border-radius:14px;box-shadow:inset 0 0 0 1.5px #8886;padding:12px 14px 2px;margin:12px 0}.q p{margin:0}@media print{button{display:none}body{color:#000}}"
SHA = """const sha=t=>{const b=[...new TextEncoder().encode(t)],n=b.length*8,K=[],H=[];let i=0,c=2;const fr=x=>((x-Math.floor(x))*4294967296)|0;
while(i<64){let p=1;for(let f=2;f*f<=c;f++)if(c%f==0){p=0;break}if(p){if(i<8)H[i]=fr(Math.pow(c,1/2));K[i++]=fr(Math.pow(c,1/3))}c++}
b.push(128);while(b.length%64!=56)b.push(0);for(let s=56;s>=0;s-=8)b.push(s>31?0:(n>>>s)&255);const r=(x,k)=>(x>>>k)|(x<<(32-k));
for(let o=0;o<b.length;o+=64){const w=[];let [a,d,e,f,g,h,j,k]=H;for(let t=0;t<64;t++){if(t<16)w[t]=(b[o+4*t]<<24)|(b[o+4*t+1]<<16)|(b[o+4*t+2]<<8)|b[o+4*t+3];
else{const x=w[t-15],y=w[t-2];w[t]=(w[t-16]+(r(x,7)^r(x,18)^(x>>>3))+w[t-7]+(r(y,17)^r(y,19)^(y>>>10)))|0}
const u=(k+(r(g,6)^r(g,11)^r(g,25))+((g&h)^(~g&j))+K[t]+w[t])|0,v=((r(a,2)^r(a,13)^r(a,22))+((a&d)^(a&e)^(d&e)))|0;k=j;j=h;h=g;g=(f+u)|0;f=e;e=d;d=a;a=(u+v)|0}
[a,d,e,f,g,h,j,k].forEach((x,q)=>H[q]=(H[q]+x)|0)}return H.map(x=>(x>>>0).toString(16).padStart(8,'0')).join('')};"""
# Après l'adoption, la page tient dans sa mémoire la clé du nouvel appareil : elle répond donc comme le badge, pour une seule chose,
# laisser entrer ce téléphone dans Home Assistant. Le serveur n'a aucun droit de plus à lui donner.
JS = SHA + """
const $=i=>document.getElementById(i),secret=location.hash.slice(1);history.replaceState(null,'',location.pathname);let cle='',vus='';
if(!secret){$('dit').textContent='Scanne le QR code de ta feuille avec l\\u2019appareil photo.';$('oui').hidden=true}
$('oui').onclick=async()=>{$('oui').disabled=true;try{const d=(await(await fetch('/secours/defi',{method:'POST'})).json()).defi,f=sha('feuille:'+secret);
const r=await(await fetch('/secours',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({defi:d,preuve:sha(f+':adopter:'+d+':'+f)})})).json();
$('dit').textContent=r.texte;if(r.ok){$('oui').hidden=true;$('suite').hidden=false;$('cle').value=cle=sha('cle:'+f+':'+d);guette()}else $('oui').disabled=false}
catch(e){$('dit').textContent='Le Pi 4 ne répond pas. Es-tu sur le Wi-Fi de la maison ?';$('oui').disabled=false}};
$('copier').onclick=()=>{$('cle').select();$('cle').setSelectionRange(0,99);document.execCommand('copy');$('copier').textContent='Copiée'};
const repond=async(v,n,b)=>{b.disabled=true;try{const x=Object.values((await(await fetch('/badge')).json()).choix).find(y=>y.verbe==v&&y.n==n);if(!x)throw 0;const r=await(await fetch('/reponse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({appareil:'iphone',verbe:x.verbe,n:x.n,defi:x.defi,preuve:sha(cle+':'+x.verbe+':'+x.n+':'+x.defi+':'+cle)})})).json();
$('etat').textContent=r.ok&&x.verbe=='entrer'?'Accordé. Retourne dans l\\u2019app Home Assistant et reconnecte-toi, tu as 10 minutes.':r.texte}catch(e){$('etat').textContent='Ça n\u2019attend plus, ou le Pi 4 ne répond pas. Recommence.'}vus='';$('attente').textContent=''};
const OU={ici:'depuis ce téléphone',maison:'depuis un autre appareil de la maison',box:'par Internet, depuis ta box',inconnu:'par Internet, je ne sais pas dire d\\u2019où'};
async function guette(){if(!document.hidden)try{const j=await(await fetch('/badge')).json(),l=Object.values(j.choix).filter(x=>x.verbe=='entrer'&&OU[x.ou]),s=l.map(x=>x.n).join();
if(s!=vus){vus=s;const a=$('attente');a.textContent='';for(const x of l){const q=document.createElement('div'),p=document.createElement('p'),o=document.createElement('button'),n=document.createElement('button');q.className='q';
p.textContent='N° '+x.n+' · '+x.qui+', '+OU[x.ou]+'.';o.textContent='C\\u2019est moi, laisser entrer';n.textContent='Ce n\\u2019est pas moi';n.className='g';o.onclick=()=>repond('entrer',x.n,o);
n.onclick=()=>repond('chasser',x.n,n);q.append(p,o,n);a.append(q)}if(l.length)$('etat').textContent=''}}catch(e){}setTimeout(guette,3000)}
document.addEventListener('visibilitychange',()=>{vus=''});"""
SECOURS = f"""<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>SkyShield, secours</title><style>{STYLE}</style>
<h1>Faire de cet appareil ta clé</h1><p id=dit>L’ancien appareil ne vaudra plus rien, et cette feuille non plus.</p><button id=oui>Oui, c’est mon nouvel appareil</button>
<div id=suite hidden><h2>1. Home Assistant sur ce téléphone</h2><p>Garde cette page ouverte. Ouvre l’app Home Assistant et connecte-toi. Quand elle dit « SkyShield retient cette connexion », reviens ici.</p><div id=attente></div><p id=etat role=status></p>
<h2>2. Le raccourci du badge</h2><p>Copie cette clé, puis colle-la dans le raccourci « SkyShield », à la place de l’ancienne.</p><textarea id=cle readonly></textarea><button id=copier>Copier la clé</button>
<h2>3. Une nouvelle feuille</h2><p>Badge, choisis « Feuille de secours » et imprime-la. Celle-ci ne vaut plus rien.</p></div>
<script>{JS}</script></html>"""
EMPREINTE = base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
CSP = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{EMPREINTE}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
SANS_JS = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"


def feuille(adresse, secret, quand):
    import io, segno
    b = io.BytesIO()
    segno.make(f"{adresse}/secours#{secret}", error="q", micro=False).save(b, kind="svg", scale=6, border=4, xmldecl=False, svgns=True)
    return f"""<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Feuille de secours SkyShield</title><style>{STYLE}</style>
<h1>Feuille de secours SkyShield</h1><p>Faite le {quand}. Elle ne sert qu’une fois. L’ancienne ne vaut plus rien, déchire-la.</p>{b.getvalue().decode()}
<ol><li>iPhone perdu ou cassé : prends le nouveau, ou l’iPad.</li><li>Mets-le sur le Wi-Fi de la maison, adresse Wi-Fi privée sur « Fixe ». Un nouveau téléphone s’autorise d’abord dans l’app Deco.</li><li>Scanne ce QR code avec l’appareil photo et suis la page : elle fait de lui ta clé, et le laisse entrer dans Home Assistant.</li></ol>
<p>Il te faudra aussi ton mot de passe Home Assistant et ton code à 6 chiffres (app « Mots de passe » d’Apple, ou la clé écrite sur ton kit).</p>
<p>Imprime depuis le bouton Partager, puis ferme cette page : elle ne se rouvre pas. Ne la photographie pas.</p></html>"""


def annonce(k, dit="", fait=False):
    """Après le badge : ce que Kevin va changer lui-même dans la maison, pour que le veilleur n'y voie pas un intrus."""
    sujets = ("mises à jour", "tout")
    corps = f"<h1>{'C’est noté' if fait else 'Pas noté'}</h1><p>{html.escape(dit)}</p><p>Tu peux fermer cette page.</p>" if fait else (
        "<h1>Que vas-tu changer ?</h1><p>Pendant 30 minutes, je ne dirai rien là-dessus. Le reste, je te le signale comme d’habitude.</p>" + (f"<p><b>{html.escape(dit)}</b></p>" if dit else "") +
        "".join(f"<form method=post action=\"/annonce?k={html.escape(k)}\"><input type=hidden name=sujet value=\"{s}\"><button{' class=g' * (s == 'tout')}>{t}</button></form>" for s, t in zip(sujets, ("Des mises à jour", "Plusieurs choses"))) +
        f"<form method=post action=\"/annonce?k={html.escape(k)}\"><label for=s>Ou écris-le, avec son nom si c’est un module nouveau</label><input id=s name=sujet maxlength=120 autocomplete=off placeholder=\"Exemple : j’installe Alarmo\"><button class=g>Noter</button></form>")
    return f"<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\"><title>SkyShield</title><style>{STYLE}input:not([type=hidden]){{width:100%;box-sizing:border-box;font:17px -apple-system,system-ui,sans-serif;min-height:50px;border-radius:12px;border:1.5px solid #8886;background:none;color:inherit;padding:0 14px;margin:8px 0 14px}}</style>{corps}</html>"


def coupure(faite=None, deja=False):
    """Ouverte depuis le lien d'une alerte, de n'importe où. Elle ne sait que couper, et l'ouvrir ne coupe rien."""
    corps = ("<h1>Tout couper ?</h1><p>Claude n’a plus aucun accès, plus personne n’entre dans Home Assistant depuis l’extérieur, toi compris, et SkyOS se met en pause. La maison continue : volets, chauffage, voix.</p>"
             "<form method=post><button class=r>Tout couper</button></form><p>Pour rouvrir : ton badge, à la maison.</p>") if faite is None else (
        f"<h1>{'C’était déjà coupé' if deja else 'C’est coupé'}</h1><ul>{''.join(f'<li>{html.escape(n)} : {html.escape(t)}</li>' for n, t, _ in faite)}</ul><p>Pour rouvrir : ton badge, à la maison.</p>")
    return f"<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=robots content=noindex><meta name=viewport content=\"width=device-width,initial-scale=1\"><title>SkyShield</title><style>{STYLE}</style>{corps}</html>"
