"""Valida os fluxos antes de importar: sintaxe do Python de cada Code, e as
regras do sandbox que este lab impoe (README do n8n, secao 8).

O n8n embrulha o script do Code numa funcao, por isso `return` no topo e
legal -- o validador embrulha igual para conferir a sintaxe.
"""
import ast, json, sys, glob

PROIBIDO = {
    "hasattr": "o sandbox do Python nao define hasattr",
    "getattr": "o sandbox do Python nao define getattr",
    "globals": "globals() nao esta definido no sandbox",
    "_input": "so _items e injetado; _input nao existe",
    "_json": "so _items e injetado; _json nao existe",
    "_node": "so _items e injetado; _node nao existe",
}
IMPORTS_OK = {"json", "time", "datetime", "math", "re"}

falhas = []
avisos = []
for arq in sorted(glob.glob("*.json")):
    d = json.load(open(arq, encoding="utf-8"))
    nomes = [n["name"] for n in d["nodes"]]
    if len(nomes) != len(set(nomes)):
        falhas.append(f"{arq}: nomes de no repetidos")
    if not d.get("id"):
        falhas.append(f"{arq}: sem id fixo -- import:workflow criaria copia")
    # Toda conexao tem de apontar para no existente.
    for origem, c in d["connections"].items():
        if origem not in nomes:
            falhas.append(f"{arq}: conexao parte de no inexistente '{origem}'")
        for ramo in c.get("main", []):
            for lig in ramo:
                if lig["node"] not in nomes:
                    falhas.append(f"{arq}: '{origem}' aponta para no inexistente '{lig['node']}'")
    # Nos de leitura precisam de alwaysOutputData.
    for n in d["nodes"]:
        if n["type"].endswith("readWriteFile") and \
           n["parameters"].get("operation") == "read" and not n.get("alwaysOutputData"):
            falhas.append(f"{arq}: '{n['name']}' le sem alwaysOutputData -- glob vazio mata o ramo")
        # Nenhum no de arquivo pode sair de /models/rotas.
        for campo in ("fileSelector", "fileName"):
            v = str(n["parameters"].get(campo, ""))
            if "/models/" in v and "/models/rotas" not in v:
                falhas.append(f"{arq}: '{n['name']}' usa caminho fora de /models/rotas: {v}")
        # O caminho do arquivo vem de $('X'). Isso so e correto se X NAO
        # ligar tambem direto no no de laco: se ligar, o ramo do laco roda
        # primeiro, o laco avanca, e o arquivo sai com o nome de um item e o
        # conteudo de outro -- medido, sin-02-rapido.json com "sin-01" dentro.
        if n["type"].endswith("readWriteFile") and \
           n["parameters"].get("operation") == "write":
            fn = str(n["parameters"].get("fileName", ""))
            import re as _re
            m = _re.search(r"\$\('([^']+)'\)", fn)
            lacos = [x["name"] for x in d["nodes"] if x["type"].endswith("splitInBatches")]
            if m and lacos:
                citado = m.group(1)
                for ramo in d["connections"].get(citado, {}).get("main", []):
                    for lig in ramo:
                        if lig["node"] in lacos:
                            falhas.append(
                                f"{arq}: '{n['name']}' tira o caminho de $('{citado}'), "
                                f"e '{citado}' tambem liga direto no laco '{lig['node']}' -- "
                                "o laco avanca antes da gravacao e o arquivo sai com nome "
                                "de um item e conteudo de outro")
        # Webhook sem webhookId fica active=true e responde 404: o n8n nao
        # registra a URL de producao. Custou um diagnostico inteiro.
        if n["type"].endswith(".webhook") and not n.get("webhookId"):
            falhas.append(f"{arq}: '{n['name']}' e webhook sem webhookId -- a URL nao registra, da 404")
        if not n["type"].endswith(".code"):
            continue
        if n["parameters"].get("language") != "python":
            falhas.append(f"{arq}: '{n['name']}' nao e Python (regra do projeto)")
        src = n["parameters"]["pythonCode"]
        embrulhado = "def _f():\n" + "".join("    " + l + "\n" for l in src.split("\n"))
        try:
            arvore = ast.parse(embrulhado)
        except SyntaxError as e:
            falhas.append(f"{arq}: '{n['name']}' sintaxe: {e}")
            continue
        for no_ast in ast.walk(arvore):
            if isinstance(no_ast, ast.Name) and no_ast.id in PROIBIDO:
                falhas.append(f"{arq}: '{n['name']}' usa {no_ast.id} -- {PROIBIDO[no_ast.id]}")
            if isinstance(no_ast, ast.Import):
                for a in no_ast.names:
                    if a.name.split(".")[0] not in IMPORTS_OK:
                        falhas.append(f"{arq}: '{n['name']}' importa '{a.name}', fora de {sorted(IMPORTS_OK)}")
            if isinstance(no_ast, ast.ImportFrom):
                if (no_ast.module or "").split(".")[0] not in IMPORTS_OK:
                    falhas.append(f"{arq}: '{n['name']}' importa de '{no_ast.module}', fora da lista")
        # item.json em vez de item["json"]: os itens de _items sao dict, entao
        # o acesso por atributo SEMPRE levanta AttributeError.
        #
        # Dentro de um try isso e so ramo morto -- inofensivo, e e o que os
        # dois fluxos de triagem fazem desde que entraram em producao. Fora de
        # um try quebra o no. Por isso: aviso num caso, falha no outro. Um
        # validador que falha nos arquivos do proprio repositorio ninguem roda.
        dentro_de_try = set()
        for t in ast.walk(arvore):
            if isinstance(t, ast.Try):
                for filho in ast.walk(t):
                    dentro_de_try.add(id(filho))
        for no_ast in ast.walk(arvore):
            if isinstance(no_ast, ast.Attribute) and no_ast.attr == "json":
                onde = f"{arq}: '{n['name']}' usa .json em vez de [\"json\"]"
                if id(no_ast) in dentro_de_try:
                    avisos.append(onde + " (dentro de try: ramo morto, inofensivo)")
                else:
                    falhas.append(onde + " -- os itens de _items sao dict; isto QUEBRA o no")
    print(f"{arq}: {len(d['nodes'])} nos, {sum(1 for n in d['nodes'] if n['type'].endswith('.code'))} Code")

print()
for a in avisos:
    print("aviso:", a)
if avisos:
    print()
if falhas:
    for f in falhas:
        print("FALHA:", f)
    sys.exit(1)
print("TUDO OK" + (" (com avisos)" if avisos else ""))
