"""Les mêmes situations que l'épreuve, mais la porte est le vrai script, dans un vrai Home Assistant 2026.12.3."""
import asyncio, json, os, sys, time, random, datetime as dt, tempfile, shutil, logging
os.environ["TZ"]="Europe/Paris"; time.tzset()
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0]=[R+"/essais"]
import yaml
from homeassistant import core, loader, config_entries, bootstrap
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dtu
import epreuve as E
from fausse_maison import FausseHA
from socle import Socle
LISTES={"todo.maison":"Maison","todo.hors_courses":"Hors courses","todo.hors_budget":"Hors budget","todo.skynet_rappels":"Skynet rappels","todo.skynet_agenda":"Skynet agenda","todo.skynet_suivis":"Skynet suivis","todo.skynet_carnet":"Skynet carnet","todo.skynet_lots":"Skynet lots"}
class Pont(FausseHA):
    """Lit et publie dans le vrai HA."""
    def __init__(s,hass,loop): s.hass,s.loop=hass,loop
    def go(s,c): return asyncio.run_coroutine_threadsafe(c,s.loop).result(60)
    def lire(s,d,sv,corps): return s.go(s.hass.services.async_call(d,sv,{k:v for k,v in corps.items()},blocking=True,return_response=True))
    def etat(s,e):
        x=s.hass.states.get(e); return x and {"state":x.state,"last_updated":x.last_updated.isoformat()}
    def publier(s,e,etat,a):
        async def f(): s.hass.states.async_set(e,etat,a)
        s.go(f())
async def main(n,d0):
    logging.basicConfig(level=logging.ERROR)
    conf=tempfile.mkdtemp(); loop=asyncio.get_running_loop()
    hass=core.HomeAssistant(conf); hass.config.config_dir=conf; hass.config.skip_pip=True
    await hass.config.async_set_time_zone("Europe/Paris")
    loader.async_setup(hass); hass.config_entries=config_entries.ConfigEntries(hass,{}); 
    await bootstrap.async_load_base_functionality(hass) if hasattr(bootstrap,"async_load_base_functionality") else None
    from homeassistant.auth import auth_manager_from_config
    hass.auth=await auth_manager_from_config(hass,[{"type":"homeassistant"}],[])
    usager=await hass.auth.async_create_user("usager",group_ids=["system-admin"])
    await async_setup_component(hass,"homeassistant",{})
    assert await async_setup_component(hass,"input_text",{"input_text":{"courses_magasin_cette_fois":{"max":255,"initial":""}}})
    porte=yaml.safe_load(open(R+"/maison/porte.yaml")); seule=yaml.safe_load(open(R+"/maison/porte_seule.yaml"))
    rec=[]
    assert await async_setup_component(hass,"script",{"script":{"skynet_porte":porte,"skynet_routines_recopier":{"sequence":[{"event":"recopier"}]}}})
    assert await async_setup_component(hass,"automation",{"automation":[dict(seule,id="s")]})
    hass.bus.async_listen("recopier",lambda e:rec.append(1))
    for nom in LISTES.values():
        r=await hass.config_entries.flow.async_init("local_todo",context={"source":"user"},data={"todo_list_name":nom}); assert r["type"]=="create_entry",r
    await hass.async_block_till_done(); await hass.async_start()
    print("listes :",sorted(s.entity_id for s in hass.states.async_all("todo")))
    F=[]; T=[]; C={}
    async def vider(l):
        it=(await hass.services.async_call("todo","get_items",{"entity_id":l,"status":["needs_action","completed"]},blocking=True,return_response=True))[l]["items"]
        if it: await hass.services.async_call("todo","remove_item",{"entity_id":l,"item":[i["uid"] for i in it]},blocking=True)
    async def lire(l): return (await hass.services.async_call("todo","get_items",{"entity_id":l,"status":["needs_action","completed"]},blocking=True,return_response=True))[l]["items"]
    sac=lambda M:{l:sorted((i["summary"],i.get("description") or "",str(i.get("due")),i["status"]) for i in I) for l,I in M.items() if l!="todo.skynet_lots"}
    user=core.Context(user_id=usager.id)
    for g in range(d0,d0+n):
        r=random.Random(g); now=dtu.now().replace(hour=12,minute=0,second=0,microsecond=0)
        L,X=E.maison(r,now)
        for l in LISTES: await vider(l)
        num={}
        for l,I in sorted(L.items(),key=lambda x:x[0]!="todo.skynet_rappels"):
            for i in I:
                d=i["description"]
                for a,b in num.items(): d=d.replace(a,b)
                x={"item":i["summary"],**({"description":d} if d else {}),**({"due_datetime":dt.datetime.fromisoformat(i["due"]).strftime("%Y-%m-%d %H:%M:%S")} if i.get("due") else {})}
                av={k["uid"] for k in await lire(l)}
                await hass.services.async_call("todo","add_item",{"entity_id":l,**x},blocking=True)
                u=next(k["uid"] for k in await lire(l) if k["uid"] not in av); num[i["uid"]]=u
                if i["status"]=="completed": await hass.services.async_call("todo","update_item",{"entity_id":l,"item":u,"status":"completed"},blocking=True)
        await hass.services.async_call("input_text","set_value",{"entity_id":"input_text.courses_magasin_cette_fois","value":X["input_text.courses_magasin_cette_fois"]},blocking=True)
        ha=Pont(hass,loop); s=await asyncio.to_thread(Socle,ha,None,None,"lui",None,lambda:now)
        await asyncio.to_thread(s.tour); G,su=await asyncio.to_thread(E.demande,r,s,now)
        if not G: continue
        av={l:await lire(l) for l in LISTES}; t0=hass.states.get("input_text.courses_magasin_cette_fois").state
        id=await asyncio.to_thread(s.lots.preparer,"essai",G,su); P=await asyncio.to_thread(s.lots.pour_la_porte,id)
        await asyncio.to_thread(s.maison.publier,P); await hass.async_block_till_done()
        if g%5==0: # sans appui : rien ne doit bouger
            await hass.services.async_call("script","skynet_porte",{"lot":id,"empreinte":P["empreinte"]},blocking=True)
            if sac({l:await lire(l) for l in LISTES})!=sac(av) and P["sorte"]=="oui": F.append((g,"écrit sans appui"))
        t=time.time()
        await hass.services.async_call("script","skynet_porte",{"lot":id,"empreinte":P["empreinte"]},blocking=True,context=user)
        if P["ops"]: T.append((time.time()-t)/len(P["ops"]))
        if g%3==0: await hass.services.async_call("script","skynet_porte",{"lot":id,"empreinte":P["empreinte"]},blocking=True,context=user)
        await asyncio.to_thread(s.tour); await hass.async_block_till_done()
        if hass.states.get("sensor.skynet_cerveau_lot").attributes["sorte"]=="reprise": F.append((g,"une reprise a été nécessaire",hass.states.get("sensor.skynet_cerveau_lot").attributes["ops"],await lire("todo.skynet_lots")))
        await asyncio.to_thread(s.tour)
        Lo=await asyncio.to_thread(s.lots.lire,id); C[Lo["etat"]]=C.get(Lo["etat"],0)+1
        M={l:await lire(l) for l in LISTES}
        if Lo["etat"] not in("verifie","partiel") or any(x["etat"]=="rate" for x in Lo["gestes"]): F.append((g,Lo["etat"],[(x["verbe"],x.get("sorte"),x.get("titre"),x["raison"]) for x in Lo["gestes"] if x["etat"]=="rate"],[o for o in Lo["plus"]["ops"] if str(o["n"]) not in Lo["plus"].get("faites",{})][:2]))
        if Lo["plus"].get("faites") and "different" in Lo["plus"]["faites"].values(): F.append((g,"different",[o for o in Lo["plus"]["ops"] if Lo["plus"]["faites"].get(str(o["n"]))=="different"][:2]))
        ha.L=M; ha.T={"input_text.courses_magasin_cette_fois":hass.states.get("input_text.courses_magasin_cette_fois").state}
        V=[x for x in Lo["gestes"] if x["garde"]]
        for x in V:
            if x["etat"] in("fait","deja") and not E.se_voit(ha,s,x,Lo["sujet"],Lo) and not any(E.meme(s,x,h) for h in V): F.append((g,"dit fait, pas dans la maison",x["verbe"],x.get("sorte"),x.get("titre")))
        a=await asyncio.to_thread(s.lots.annuler,id)
        if a:
            P=await asyncio.to_thread(s.lots.pour_la_porte,a); await asyncio.to_thread(s.maison.publier,P)
            await hass.services.async_call("script","skynet_porte",{"lot":a,"empreinte":P["empreinte"]},blocking=True,context=user)
            await asyncio.to_thread(s.tour); await hass.async_block_till_done(); await asyncio.to_thread(s.tour)
            f=sac({l:await lire(l) for l in LISTES}); z=sac(av)
            if f!=z: F.append((g,"annuler",[(l,[x for x in z[l] if x not in f[l]][:2],[x for x in f[l] if x not in z[l]][:2]) for l in z if z[l]!=f[l]]))
            if hass.states.get("input_text.courses_magasin_cette_fois").state!=t0: F.append((g,"onglets"))
    # ---- la porte seule face à ce qui n'est pas prévu
    from socle import listes as LL
    K=[]
    async def essai(nom,corps,attendu,ctx=user,appel=True,avant=None,emp=None):
        for l in LISTES: await vider(l)
        await hass.services.async_call("todo","add_item",{"entity_id":"todo.maison","item":"Lait","description":"×2"},blocking=True)
        await hass.services.async_call("todo","add_item",{"entity_id":"todo.skynet_rappels","item":"Appel","due_datetime":"2027-03-30 09:00:00"},blocking=True)
        if avant: await avant()
        u=(await lire("todo.maison"))[0]; c=corps(u,(await lire("todo.skynet_rappels"))[0]); c.setdefault("numeros",{})
        for k,o in enumerate(c["ops"],1): o.setdefault("n",k); o.setdefault("s",LL.signature(o))
        hass.states.async_set("sensor.skynet_cerveau_lot",c["lot"],c); await hass.async_block_till_done()
        if appel: await hass.services.async_call("script","skynet_porte",{"lot":c["lot"],"empreinte":emp or c["empreinte"]},blocking=True,context=ctx)
        await hass.async_block_till_done()
        M={l:await lire(l) for l in LISTES}; ok=attendu(M); K.append((nom,"bon" if ok else "RATÉ")); 
        if not ok: print(nom,M)
    noms=lambda M:sorted(i["summary"] for i in M["todo.maison"])
    ajout=lambda sorte,**x:(lambda u,r:{"lot":"L1","empreinte":"e","sorte":sorte,"ops":[dict({"v":"ajouter","l":"todo.maison","t":"Pain","d":""},**x)]})
    await essai("appui",ajout("oui"),lambda M:noms(M)==["Lait","Pain"])
    await essai("sans appui",ajout("oui"),lambda M:noms(M)==["Lait"],ctx=core.Context())
    await essai("autre version",ajout("oui"),lambda M:noms(M)==["Lait"],emp="vieux")
    await essai("demande claire, sans écran",ajout("direct"),lambda M:noms(M)==["Lait","Pain"],appel=False)
    await essai("demande claire qui retire",lambda u,r:{"lot":"L1","empreinte":"e","sorte":"direct","ops":[{"v":"retirer","l":"todo.maison","u":u["uid"],"t":"Lait","si":LL.empreinte(u)}]},lambda M:noms(M)==["Lait"],appel=False)
    await essai("liste interdite",ajout("oui",l="todo.autre"),lambda M:noms(M)==["Lait"] and not M["todo.skynet_lots"])
    await essai("verbe interdit",ajout("oui",v="tout_effacer"),lambda M:noms(M)==["Lait"])
    await essai("texte ailleurs",lambda u,r:{"lot":"L1","empreinte":"e","sorte":"oui","ops":[{"v":"texte","l":"input_text.autre","t":"x","si":""}]},lambda M:not M["todo.skynet_lots"])
    await essai("reprise jamais acceptée",ajout("reprise"),lambda M:noms(M)==["Lait"],appel=False)
    await essai("ligne changée entre-temps",lambda u,r:{"lot":"L1","empreinte":"e","sorte":"oui","ops":[{"v":"retirer","l":"todo.maison","u":u["uid"],"t":"Lait","si":LL.empreinte(dict(u,description="autre"))}]},lambda M:noms(M)==["Lait"])
    async def note():
        o={"v":"ajouter","l":"todo.maison","t":"Pain","d":""}
        await hass.services.async_call("todo","add_item",{"entity_id":"todo.skynet_lots","item":"L1","description":json.dumps({"lot":"L1","empreinte":"e","s":[LL.signature(o)],"fini":True,"tour":0,"ok":True})},blocking=True)
    await essai("reprise acceptée",ajout("reprise"),lambda M:noms(M)==["Lait","Pain"] and '"tour": 1' in M["todo.skynet_lots"][0]["description"].replace('"tour":1','"tour": 1'),appel=False,avant=note)
    await essai("reprise d'autre chose",ajout("reprise",t="Vin"),lambda M:noms(M)==["Lait"],appel=False,avant=note)
    await essai("texte JSON tout en chaînes",ajout("oui",d='{"a":"b","c":"d"}'),lambda M:any(i.get("description")=='{"a":"b","c":"d"}' for i in M["todo.maison"]))
    await essai("texte avec du code de modèle",ajout("oui",d="{{ states('sun.sun') }} «é» \\ ' \" fin"),lambda M:any(i.get("description")=="{{ states('sun.sun') }} «é» \\ ' \" fin" for i in M["todo.maison"]))
    await essai("texte qui ressemble à un nombre",ajout("oui",t="123",d="007"),lambda M:any(i["summary"]=="123" and i.get("description")=="007" for i in M["todo.maison"]))
    await essai("rappel au changement d'heure",lambda u,r:{"lot":"L1","empreinte":"e","sorte":"oui","ops":[{"v":"changer","l":"todo.skynet_rappels","u":r["uid"],"t":"Appel","d":"","q":"2027-03-27T09:00:00+01:00","si":LL.empreinte(r)}]},lambda M:M["todo.skynet_rappels"][0]["due"]=="2027-03-27T09:00:00+01:00")
    await essai("81 opérations",lambda u,r:{"lot":"L1","empreinte":"e","sorte":"oui","ops":[{"v":"ajouter","l":"todo.maison","t":f"P{k}","d":""} for k in range(81)]},lambda M:noms(M)==["Lait"])
    print(K); F+=[(k,) for k in K if k[1]!="bon"]
    print(n,"situations ;",len({f[0] for f in F}),"en faute ;",C,"; %.0f ms par opération"%(1000*sum(T)/max(1,len(T))),"; routines recopiées",len(rec))
    for f in F[:8]: print(str(f)[:700])
    await hass.async_stop(); shutil.rmtree(conf,ignore_errors=True)
asyncio.run(main(int(sys.argv[1]),int(sys.argv[2])))
