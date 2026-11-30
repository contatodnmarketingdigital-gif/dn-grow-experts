"""Atualização diária na NUVEM (GitHub Actions), sem depender do computador ligado. Criado em 29/11/2026.

O que faz, com dados até ontem (horário de Brasília):
  1. Puxa da API do Meta o gasto, os leads e as compras por campanha e dia das contas da Brain Pro, da Jéssica e da Metrik
     (contas em nuvem/config.json; tokens nos segredos do GitHub: META_ACCESS_TOKEN, META_ACCESS_TOKEN_JESSICA, META_ACCESS_TOKEN_METRIK).
  2. Brain Pro: soma às vendas reais (nuvem/dados/brainpro_vendas_reais.json) os webhooks da Greenn, Voomp e Asaas recebidos
     desde a última base (segredo VOOMP_KEY_BRAINPRO). Investido com imposto (×1,1383); líquido = plataforma menos taxas.
  3. Troca só os números (mês, últimos 15 dias, campanhas, vendas reais) no bloco /*DADOS*/ de projetos.html e do quadro
     embutido no index.html. Estratégia, orgânico, relatório e semana a semana ficam como a última rodada deste computador.
Uso: python nuvem/atualizar.py   (local também funciona, com as variáveis de ambiente)"""
import json, os, re, sys, html, time, urllib.request, urllib.parse, datetime as dt
from collections import defaultdict
AQUI = os.path.dirname(os.path.abspath(__file__)); SITE = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
CFG = json.load(open(os.path.join(AQUI, "config.json"), encoding="utf-8"))
API = "https://graph.facebook.com/v21.0"
EVENTOS = {"lead": ["lead", "offsite_conversion.fb_pixel_lead", "omni_lead", "onsite_conversion.lead_grouped"],
           "compra": ["purchase", "offsite_conversion.fb_pixel_purchase", "omni_purchase", "onsite_web_purchase"]}
DIAS = 15
BRT = dt.timezone(dt.timedelta(hours=-3))
AGORA = dt.datetime.now(BRT)
ATE = AGORA.date() - dt.timedelta(days=1)
INI_MES = ATE.replace(day=1); INI_15 = ATE - dt.timedelta(days=DIAS - 1)
DIAS15 = [str(INI_15 + dt.timedelta(days=i)) for i in range(DIAS)]
LOG = []

def segredo(nome):
    """Lê o segredo e tira espaço, quebra de linha e aspas que vêm junto ao colar no GitHub."""
    v = (os.environ.get(nome) or "").strip().strip('"').strip("'").strip()
    return v or None

def zero(): return dict(sp=0.0, lead=0.0, buy=0.0, rec=0.0)
def somar(a, l):
    for k in ("sp", "lead", "buy", "rec"): a[k] += l[k] or 0
def acao(lista, nomes):
    d = {a["action_type"]: float(a["value"]) for a in (lista or [])}
    return next((d[n] for n in nomes if n in d), 0.0)

def graph(caminho, params, token):
    url = f"{API}/{caminho}?" + urllib.parse.urlencode({**params, "access_token": token})
    out = []
    while url:
        for tent in range(4):
            try:
                with urllib.request.urlopen(url, timeout=90) as r: j = json.load(r); break
            except urllib.error.HTTPError as e:
                corpo = e.read().decode("utf-8", "ignore")[:300]
                if tent == 3 or e.code in (400, 401, 403): raise SystemExit(f"Meta API {e.code}: {corpo}")
                time.sleep(5 * (tent + 1))
            except Exception:
                if tent == 3: raise
                time.sleep(5 * (tent + 1))
        out += j.get("data", [])
        url = (j.get("paging") or {}).get("next")
    return out

def insights(cliente):
    c = CFG[cliente]; tk = segredo(c["token_env"])
    if not tk: LOG.append(f"{cliente}: sem o segredo {c['token_env']}, ficam os números anteriores"); return None
    linhas = []
    for conta in c["contas"]:
        try:
            for i in graph(f"act_{conta['id']}/insights", {"level": "campaign", "time_increment": 1, "limit": 500,
                           "fields": "campaign_name,spend,actions,action_values",
                           "time_range": json.dumps({"since": str(min(INI_MES, INI_15)), "until": str(ATE)})}, tk):
                i["_conta"] = conta["nome"]; linhas.append(i)
        except SystemExit as e:
            LOG.append(f"{cliente}/{conta['nome']}: {e}"); return None   # conta falhou: não troca nada desse cliente
    return linhas

def montar(linhas, produto_de, campos_prod, imposto=1.0):
    prods = {}
    for i in linhas:
        sp = float(i.get("spend") or 0)
        if sp <= 0: continue
        nome = i["campaign_name"].replace("Tr�fego", "Tráfego").replace("�", "")
        pid = produto_de(nome)
        res = campos_prod(pid)["resultado"]
        lead = acao(i.get("actions"), ["link_click"] if res == "perfil" else EVENTOS["lead"])
        l = dict(sp=sp * imposto, lead=lead, buy=acao(i.get("actions"), EVENTOS["compra"]), rec=acao(i.get("action_values"), EVENTOS["compra"]))
        pr = prods.setdefault(pid, dict(id=pid, **campos_prod(pid), mes=zero(), dias={x: zero() for x in DIAS15}, campanhas={}))
        if i["date_start"] >= str(INI_MES):
            somar(pr["mes"], l); somar(pr["campanhas"].setdefault(nome, dict(nome=nome, conta=i["_conta"], **zero())), l)
        if i["date_start"] in pr["dias"]: somar(pr["dias"][i["date_start"]], l)
    out = []
    for pr in sorted(prods.values(), key=lambda x: -x["mes"]["sp"]):
        if pr["mes"]["sp"] <= 0 and not any(v["sp"] for v in pr["dias"].values()): continue
        pr["dias"] = [dict(dia=k, **v) for k, v in pr["dias"].items()]
        pr["campanhas"] = sorted(pr["campanhas"].values(), key=lambda c: -c["sp"])[:12]
        out.append(pr)
    return out

# ---------- Brain Pro ----------
def produto_brainpro(nome):
    u = nome.upper()
    for p in sorted(CFG["brainpro"]["perfis"].values(), key=lambda p: p["prioridade_filtro"]):
        f = p["filtro_campanha"]
        if any(x.upper() not in u for x in f.get("todos", [])): continue
        if f.get("algum") and not any(x.upper() in u for x in f["algum"]): continue
        if any(x.upper() in u for x in f.get("nenhum", [])): continue
        return p["id"]
    return "outros"

def campos_brainpro(pid):
    p = CFG["brainpro"]["perfis"].get(pid) or {}
    return dict(nome=p.get("nome_curto") or "Outros", resultado=p.get("resultado", "lead"), ticket=p.get("ticket"), status=p.get("status", ""))

CAMPOS_V = ("novas", "valor_novas", "parcelas", "valor_parcelas", "liquido", "aguardando", "valor_aguardando", "recusadas", "estornos", "inscricoes")

def vendas_brainpro():
    """Base (última rodada) + webhooks a partir do dia em que a base foi gerada (esse dia e os seguintes são refeitos)."""
    base_p = os.path.join(AQUI, "dados", "brainpro_vendas_reais.json")
    base = json.load(open(base_p, encoding="utf-8"))
    c = CFG["brainpro"]; k = segredo(c["receptor_chave_env"])
    corte = base["gerado"][:10]
    if not k: LOG.append("Brain Pro: sem o segredo VOOMP_KEY_BRAINPRO, vendas reais ficam como estavam"); return base
    import lib_vendas as L
    with urllib.request.urlopen(f"{c['receptor']}?k={urllib.parse.quote(k)}&desde={corte}", timeout=90) as r:
        eventos = json.load(r)["eventos"]
    def teste_greenn(e):
        s = (e.get("corpo") or {}).get("sale"); v = s.get("id") if isinstance(s, dict) else None
        return e.get("origem") == "greenn" and str(v).isdigit() and int(v) < 1_000_000
    norm = []
    for e in eventos:
        if e.get("produto") in ("teste", "_historico") or teste_greenn(e): continue
        try: norm.append(L.normalizar(e))
        except Exception as x: LOG.append(f"evento ignorado: {x}")
    ult = {}
    for v in sorted(norm, key=lambda v: v["recebido"]): ult[(v["produto"], v["id"])] = v
    T = defaultdict(lambda: defaultdict(float))
    perfis = set(CFG["brainpro"]["perfis"])
    for e in ult.values():
        if e["dia"] < corte: continue
        plat = e.get("plataforma") or "voomp"
        p = e["produto"] if e["produto"] in perfis else ("pos" if str(e["produto"]).startswith("pos") else "outros")
        if plat == "voomp" and p == "pos-black": p = "pos"
        t = T[(p, e["dia"])]
        if e["etapa"] == "paga":
            if "inscri" in (e.get("produto_voomp") or "").lower() or e["produto"] == "pos-inscricao": t["inscricoes"] += 1; t["valor_novas"] += e["valor"]
            elif e.get("parcela") and int(e["parcela"]) > 1: t["parcelas"] += 1; t["valor_parcelas"] += e["valor"]
            else: t["novas"] += 1; t["valor_novas"] += e["valor"]
            t["liquido"] += (e.get("liquido") or 0) * (c["coproducao_voomp"] if plat == "voomp" else 1)
        elif e["etapa"] == "aguardando": t["aguardando"] += 1; t["valor_aguardando"] += e["valor"]
        elif e["etapa"] == "recusada": t["recusadas"] += 1
        elif e["etapa"] == "estorno": t["estornos"] += 1
    # dia do corte: a base pode ter correção de tela; fica o maior entre base e webhook, campo a campo
    antigos = {(d["produto"], d["dia"]): d for d in base["dias"]}
    for (p, dia), t in T.items():
        if dia == corte and (p, dia) in antigos:
            for cc in CAMPOS_V: t[cc] = max(t.get(cc, 0), antigos[(p, dia)].get(cc, 0))
    dias = [d for d in base["dias"] if d["dia"] < corte or (d["produto"], d["dia"]) not in T]
    dias += [{"produto": p, "dia": d, **{cc: round(t.get(cc, 0), 2) for cc in CAMPOS_V}} for (p, d), t in T.items()]
    out = dict(base, gerado=AGORA.strftime("%Y-%m-%dT%H:%M"), dias=sorted(dias, key=lambda x: (x["dia"], x["produto"])),
               eventos_webhook=len(ult), fonte_nuvem=True)
    json.dump(out, open(base_p, "w", encoding="utf-8"), ensure_ascii=False)
    return out

def brainpro():
    linhas = insights("brainpro")
    if linhas is None: return None
    prods = montar(linhas, produto_brainpro, campos_brainpro, CFG["brainpro"]["imposto"])
    vr = vendas_brainpro(); por = {p["id"]: p for p in prods}
    for x in vr["dias"]:
        dia = dt.date.fromisoformat(x["dia"])
        if x["produto"] not in por or dia > ATE: continue
        for chave, ok in (("real_mes", dia >= INI_MES), ("real_15", dia >= INI_15)):
            if not ok: continue
            r = por[x["produto"]].setdefault(chave, dict(novas=0, valor_novas=0, parcelas=0, valor_parcelas=0, liquido=0))
            for kk in r: r[kk] += x.get(kk) or 0
    for p in prods:
        if "real_mes" in p: p["real_ate"] = str(ATE)
    return prods

def por_regras(cliente):
    linhas = insights(cliente)
    if linhas is None: return None
    regras = CFG[cliente]["regras"]
    def pid_de(nome):
        u = nome.upper()
        return next((a for a, n, t, chaves in regras if any(c in u for c in chaves)), "outros")
    def campos(pid):
        a, n, t = next(((a, n, t) for a, n, t, ch in regras if a == pid), ("outros", "Outros", "lead"))
        return dict(nome=n, resultado=t, rotulo_res="visitas ao perfil" if t == "perfil" else "leads")
    return montar(linhas, pid_de, campos)

# ---------- troca no site ----------
NUMEROS = ("mes", "dias", "campanhas", "real_mes", "real_15", "real_ate")

def juntar(antigo, novos):
    """Produtos novos com os números de hoje; o que não é número (estratégia, semana a semana, notas) vem do antigo."""
    velho = {p["id"]: p for p in antigo.get("produtos", [])}
    out = []
    for p in novos:
        q = dict(velho.get(p["id"], {}))
        for kk in NUMEROS: q.pop(kk, None)
        q.update(p); out.append(q)
    return out

def trocar(arquivo, escapado=False):
    s = open(arquivo, encoding="utf-8").read()
    ini, fim = "/*DADOS*/const DADOS = ", "/*FIM-DADOS*/"
    a = s.index(ini) + len(ini); b = s.index(fim, a)
    bruto = s[a:b].rstrip().rstrip(";")
    if escapado: bruto = html.unescape(bruto)
    d = json.loads(bruto.replace("<\\/", "</"))
    for pj in d["projetos"]:
        novos = NOVOS.get(pj["id"])
        if novos is None: continue
        pj["produtos"] = juntar(pj, novos)
        pj["periodo_mes"] = [str(INI_MES), str(ATE)]
        if pj.get("periodo_dias") is not None: pj["periodo_dias"] = [DIAS15[0], DIAS15[-1]]
    d["geradoEm"] = AGORA.strftime("%d/%m/%Y %H:%M")
    d["atualizadoNaNuvem"] = True
    novo = json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + ";"
    if escapado: novo = html.escape(novo, quote=True)
    open(arquivo, "w", encoding="utf-8").write(s[:a] + novo + s[b:])

if __name__ == "__main__":
    NOVOS = {"brainpro": brainpro(), "jessica": por_regras("jessica"), "metrik": por_regras("metrik")}
    trocar(os.path.join(SITE, "projetos.html"))
    idx = os.path.join(SITE, "index.html")
    if "/*DADOS*/" in open(idx, encoding="utf-8").read(): trocar(idx, escapado=True)
    for k, v in NOVOS.items():
        print(f"{k}: " + ("sem atualização" if v is None else " · ".join(f"{p['nome']} R$ {p['mes']['sp']:.0f}" for p in v)))
    print(f"gerado {AGORA:%d/%m/%Y %H:%M} · dados até {ATE:%d/%m}")
    for l in LOG: print("AVISO:", l)
    # status da rodada (sem nenhuma chave): quem atualizou e o que faltou, para conferir sem abrir o log do GitHub
    status = dict(rodada=AGORA.strftime("%d/%m/%Y %H:%M"), dados_ate=str(ATE),
                  segredos={k: bool(os.environ.get(k)) for k in ("META_ACCESS_TOKEN", "META_ACCESS_TOKEN_JESSICA", "META_ACCESS_TOKEN_METRIK", "VOOMP_KEY_BRAINPRO")},
                  # impressão digital (tamanho + 6 primeiros caracteres do SHA-256), para comparar com a chave do computador sem revelar nada
                  impressao={k: (f"{len(segredo(k))} · {__import__('hashlib').sha256(segredo(k).encode()).hexdigest()[:6]}" if segredo(k) else None)
                             for k in ("META_ACCESS_TOKEN", "META_ACCESS_TOKEN_JESSICA", "META_ACCESS_TOKEN_METRIK", "VOOMP_KEY_BRAINPRO")},
                  clientes={k: ("atualizado" if v is not None else "sem atualização") for k, v in NOVOS.items()}, avisos=LOG)
    json.dump(status, open(os.path.join(AQUI, "dados", "status.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
