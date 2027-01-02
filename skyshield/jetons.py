"""Sur le Pi 4, à l'installation : Kevin tape le nom, le mot de passe (et le code à 6 chiffres) d'un compte Home Assistant ;
ce programme en tire une clé longue durée et l'écrit dans un fichier fermé. Le mot de passe n'est ni gardé ni affiché.
  jetons.py <adresse de HA> <nom de la clé> <fichier> [préfixe devant la clé] [simple]
« simple » : le compte « Contrôle », qui ne doit surtout PAS être administrateur."""
import asyncio, getpass, json, os, sys
import httpx, websockets


async def cle(ha, nom, compte, mdp, code=lambda: input("Code à 6 chiffres : "), simple=False):
    cid = ha + "/"
    async with httpx.AsyncClient(trust_env=False, timeout=20) as h:
        def lu(r):
            if r.status_code == 403 and "SkyShield" in r.text:  # le bloqueur est déjà posé : il fait son travail
                raise SystemExit("SkyShield retient cette connexion. Badge, « Laisser entrer », puis relance cette étape dans les 10 minutes.")
            return r.json()
        f = lu(await h.post(ha + "/auth/login_flow", json={"client_id": cid, "handler": ["homeassistant", None], "redirect_uri": cid}))
        r = lu(await h.post(f"{ha}/auth/login_flow/{f['flow_id']}", json={"client_id": cid, "username": compte, "password": mdp}))
        while r.get("type") == "form" and r.get("step_id") == "mfa" and not r.get("errors"):
            r = lu(await h.post(f"{ha}/auth/login_flow/{f['flow_id']}", json={"client_id": cid, "code": code()}))
        if r.get("type") != "create_entry":
            raise SystemExit("Home Assistant refuse : nom, mot de passe ou code. Attention, il bloque après 10 essais faux.")
        t = lu(await h.post(ha + "/auth/token", data={"client_id": cid, "grant_type": "authorization_code", "code": r["result"]}))
        async with websockets.connect(ha.replace("http", "ws", 1) + "/api/websocket", proxy=None) as w:
            async def dire(m):
                await w.send(json.dumps(m))
                return json.loads(await w.recv())
            await w.recv()
            await dire({"type": "auth", "access_token": t["access_token"]})
            u = await dire({"id": 1, "type": "auth/current_user"})
            if u["result"]["is_admin"] is simple:
                raise SystemExit("Ce compte est administrateur : il ne prouverait rien. Enlève-lui ce droit." if simple else "Ce compte n'est pas administrateur.")
            j = await dire({"id": 2, "type": "auth/long_lived_access_token", "client_name": nom, "lifespan": 3650})
        if not j.get("success"):
            m = j.get("error", {}).get("message") or ""
            raise SystemExit(f"Pas de clé : {m}" + ("" if "SkyShield" in m else " (une clé de ce nom existe peut-être déjà)."))
        await h.post(ha + "/auth/revoke", data={"token": t["refresh_token"]})  # la connexion qui a servi est refermée
        return j["result"]


if __name__ == "__main__":
    ha, nom, fic = sys.argv[1:4]
    k = asyncio.run(cle(ha, nom, input("Nom du compte : ").strip(), getpass.getpass("Mot de passe (rien ne s'affiche) : "), simple="simple" in sys.argv[5:]))
    with open(os.open(fic, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write((sys.argv[4] if sys.argv[4:] else "") + k + "\n")
    print("Clé enregistrée.")
