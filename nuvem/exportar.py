"""Roda NESTE computador (e no fim do montar_dados.py): leva para o repositório o que a atualização da nuvem precisa.
- nuvem/config.json: contas do Meta de cada cliente (sem token), regras de produto da Jéssica e da Metrik, perfis de produto da Brain Pro.
- nuvem/lib_vendas.py: o mesmo tradutor de eventos de venda (Greenn, Voomp, Asaas) do bater_voomp.py da Brain Pro.
- nuvem/dados/brainpro_vendas_reais.json: vendas reais por produto e dia (sem dado pessoal), base para a nuvem somar os webhooks novos.
Uso: py -3 -I nuvem/exportar.py"""
import json, os, sys, glob, importlib.util, shutil
AQUI = os.path.dirname(os.path.abspath(__file__))
DN = os.path.abspath(os.path.join(AQUI, "..", ".."))           # DN Marketing Digital
CLI = os.path.abspath(os.path.join(DN, ".."))                   # Clientes
BP = os.path.join(CLI, "Brainpro Alexandre", "trafego")

spec = importlib.util.spec_from_file_location("md", os.path.join(DN, "dn-grow-projetos", "montar_dados.py"))
md = importlib.util.module_from_spec(spec); spec.loader.exec_module(md)

def contas(pasta):
    c = json.load(open(os.path.join(CLI, pasta, "trafego", "relatorio-diario.json"), encoding="utf-8"))
    return dict(token_env=c["token_env"], contas=[dict(id=x["id"], nome=x["nome"]) for x in c["contas"]])

perfis = {}
for f in sorted(glob.glob(os.path.join(BP, "produtos", "perfis", "*.json"))):
    if os.path.basename(f).startswith("_"): continue
    p = json.load(open(f, encoding="utf-8"))
    perfis[p["id"]] = dict(id=p["id"], nome_curto=p.get("nome_curto"), resultado=p.get("resultado", "lead"), status=p.get("status", ""),
                           ticket=(p.get("economia") or {}).get("ticket"), filtro_campanha=p["filtro_campanha"], prioridade_filtro=p.get("prioridade_filtro", 50))
cfg = dict(
    brainpro=dict(**contas("Brainpro Alexandre"), perfis=perfis, imposto=1.1383,
                  receptor="https://brainpro-vendas-voomp.netlify.app/api/voomp", receptor_chave_env="VOOMP_KEY_BRAINPRO", coproducao_voomp=2),
    jessica=dict(**contas("Jessica Cristianni"), regras=md.REGRAS_JESSICA),
    metrik=dict(**contas("Metrik"), regras=md.REGRAS_METRIK),
)
json.dump(cfg, open(os.path.join(AQUI, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# tradutor de eventos: o mesmo código do bater_voomp.py (do URL até antes do main)
src = open(os.path.join(BP, "vendas-voomp", "bater_voomp.py"), encoding="utf-8").read()
trecho = src[src.index("URL = "):src.index("def main(")]
open(os.path.join(AQUI, "lib_vendas.py"), "w", encoding="utf-8").write(
    '"""Cópia automática (nuvem/exportar.py) do tradutor de eventos do bater_voomp.py da Brain Pro. Não editar aqui."""\n'
    "import os, datetime as dt, unicodedata\n"
    "class comum:  # o bater_voomp usa só o norm() da peça comum\n"
    "    @staticmethod\n"
    "    def norm(s): return unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()\n\n" + trecho)

vr = os.path.join(BP, "produtos", "dados", "vendas_reais.json")
if os.path.exists(vr): shutil.copyfile(vr, os.path.join(AQUI, "dados", "brainpro_vendas_reais.json"))
print("nuvem: config.json, lib_vendas.py e vendas reais da Brain Pro exportados")
