# Instalar o FM App (Windows + Android) — guia do zero

Este guia é pra quem vai rodar a **própria instância** do app, com a
**própria conta MT5**. No fim você vai ter o app instalado no seu celular
Android, mostrando os painéis e a conta ao vivo, acessível de qualquer lugar,
e se atualizando sozinho quando sair versão nova.

É tudo isolado: sua conta, seu token, suas ordens ficam só na sua máquina.

## O que você precisa antes de começar

- [ ] Um **PC com Windows** que possa ficar ligado enquanto você usa o app
      (é ele que roda o MT5 e o servidor).
- [ ] **MetaTrader 5** instalado e logado na sua conta/corretora.
- [ ] Um **celular Android** com o **Chrome**.
- [ ] Uma conta no **GitHub** (te adicionaram como colaborador do repositório).
- [ ] 30–40 min. Faça na ordem — cada passo depende do anterior.

---

## Passo 1 — Baixar o código

1. Instale o **Git**: https://git-scm.com/download/win (pode aceitar tudo no
   padrão; ele já traz o gerenciador de credenciais).
2. Instale o **Python 3**: https://www.python.org/downloads/ — na primeira
   tela **marque “Add python.exe to PATH”** antes de clicar Install.
3. Abra o **Prompt de Comando** (tecla Windows → digite `cmd` → Enter) e rode:
   ```bat
   cd %USERPROFILE%\Documents
   git clone https://github.com/rhuancoelhobr7/fm-app.git
   ```
   Vai abrir o navegador pra você logar no GitHub (autoriza). Pronto: o projeto
   ficou em `Documents\fm-app`.

> Se der “Repository not found”, é porque seu usuário ainda não foi adicionado
> como colaborador — peça pro dono do repo te convidar e aceite o convite no
> email/GitHub.

---

## Passo 2 — Preparar o MT5

1. No MT5: **Arquivo → Abrir Pasta de Dados**. Vai abrir uma janela do
   Explorer; entre na pasta **MQL5**. Deixe essa janela aberta.
2. Copie os arquivos do projeto (`Documents\fm-app\mql5\...`) pra dentro dela:
   - `Include\StateExport.mqh` → para `MQL5\Include\`
   - os 3 arquivos de `Indicators\` (terminam com **_EXP**) → para `MQL5\Indicators\`
   - `Services\AccountExport.mq5` → para `MQL5\Services\`
   - `Experts\OrderBridge.mq5` → para `MQL5\Experts\`
3. Abra o **MetaEditor** (no MT5, tecla F4). No painel Navegador à esquerda,
   dê duplo-clique em cada um dos 5 arquivos e compile com **F7**. Tem que dar
   **0 errors** em todos.
4. Volte ao MT5. Abra um gráfico de qualquer par e **arraste os 3 indicadores
   _EXP** pra cima dele (do Navegador → Indicadores). Eles substituem os
   originais — mesmo visual, só passam a exportar os dados.
5. Ligue o serviço da conta: no Navegador do MT5, seção **Serviços**, clique
   com o direito em **AccountExport → Adicionar serviço → OK**. Ele roda sem
   gráfico e sobrevive a reiniciar o terminal.
6. Ligue a execução de ordens: arraste o Expert **OrderBridge** pra cima de
   qualquer gráfico e, no topo do MT5, deixe o botão **Algo Trading** VERDE
   (ligado). (Se por enquanto você só quer ver os painéis, pode pular este item.)
7. **Anote o caminho da pasta de dados** (o começo do caminho da janela do
   passo 1). O que o backend vai precisar é essa pasta + `\MQL5\Files\app_state`.
   Exemplo típico:
   `C:\Users\SEU_USUARIO\AppData\Roaming\MetaQuotes\Terminal\<código>\MQL5\Files\app_state`

> O MT5 precisa ficar **aberto** pra exportar. Coloque o MT5 na inicialização
> do Windows se quiser que suba sozinho.

---

## Passo 3 — Subir o servidor (backend)

No Prompt de Comando:

```bat
cd %USERPROFILE%\Documents\fm-app\backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env
```

Agora edite o `.env` (abra `Documents\fm-app\backend\.env` no Bloco de Notas):

- `MT5_FILES_DIR=` → cole o caminho do **passo 2.7** (a pasta `...\app_state`).
- `API_TOKEN=` → gere um token só seu rodando no cmd:
  ```bat
  python -c "import secrets;print(secrets.token_urlsafe(32))"
  ```
  Copie o resultado e cole depois do `=`. **Guarde esse token** — você vai
  colar no celular.
- `MOCK=0` (deixe assim).
- `EXEC_ENABLED=0` por enquanto (só dry-run; troque pra `1` quando quiser
  executar ordens de verdade).

Salve. Rode o servidor com **dois cliques em `backend\run.bat`** (uma janela
preta abre e fica rodando — deixe aberta). Teste no próprio PC: abra o
navegador em `http://localhost:8420`, cole o token → os painéis aparecem.

**Subir sozinho com o Windows:** aperte `Win+R`, digite `shell:startup`, Enter,
e coloque nessa pasta um atalho pro `run.bat`.

---

## Passo 4 — Acesso de qualquer lugar (Tailscale)

O Tailscale cria uma rede privada só sua entre o PC e o celular — nada fica
exposto na internet pública.

1. No PC: baixe e instale o Tailscale (https://tailscale.com/download/windows),
   faça login (crie a conta grátis).
2. Ative o recurso HTTPS/Serve na sua conta (uma vez só): abra
   **https://login.tailscale.com/f/serve** e clique em habilitar.
3. No cmd, publique o servidor com HTTPS:
   ```bat
   tailscale serve --bg --https=443 localhost:8420
   tailscale serve status
   ```
   O `status` mostra a sua URL, tipo
   `https://SEU-PC.SEU-TALNET.ts.net`. **Anote essa URL.**
4. No **celular Android**: instale o app **Tailscale** (Play Store), logue na
   **mesma conta**, e deixe ligado (a chavinha “Connected”).

---

## Passo 5 — Instalar o app no Android

1. Com o Tailscale do celular **ligado**, abra o **Chrome** e vá na sua URL
   (a do passo 4.3): `https://SEU-PC.SEU-TALNET.ts.net`
2. Cole o **token** (o do passo 3). Os painéis aparecem.
3. Toque no menu **⋮** (canto superior direito do Chrome) → **Instalar app**
   (ou “Adicionar à tela inicial”). Confirme.

Pronto: vira um ícone próprio na tela inicial, abre em tela cheia como app, e
o token fica salvo.

---

## Passo 6 — Atualização automática (opcional, recomendado)

Faz o app se atualizar sozinho quando sair versão nova (o dono do repo faz um
merge → seu app pega em ~2 min). Como o `run.bat` roda com `--reload`, o
servidor recarrega o código novo sozinho — o updater só precisa puxar do git.

1. Teste o updater uma vez, no cmd:
   ```bat
   cd %USERPROFILE%\Documents\fm-app
   deploy\update.bat
   ```
   Deve dizer `[update] ja atualizado`.
2. Agende pra rodar sozinho a cada 2 min (rode o cmd **como Administrador**):
   ```bat
   schtasks /create /tn "FM App Update" /sc minute /mo 2 /f ^
     /tr "%USERPROFILE%\Documents\fm-app\deploy\update.bat"
   ```

Pausar quando quiser: `schtasks /change /tn "FM App Update" /disable`
(religa com `/enable`).

> **Se um update mudar os indicadores/EA (`.mq5`)**, o updater avisa mas NÃO
> mexe no MT5 — você recompila (F7) e re-anexa à mão, porque mexer em EA com
> ordem aberta é sensível. Código do servidor e do app se atualizam sozinhos.

---

## Deu ruim? (rápidos)

| Sintoma | O que ver |
|---|---|
| Painéis “sem dados” | Os indicadores _EXP não estão num gráfico, ou o `MT5_FILES_DIR` no `.env` está errado |
| Conta “offline” | O serviço AccountExport não foi iniciado, ou o MT5 está fechado |
| Execução “EA não respondeu” | O OrderBridge não está num gráfico com Algo Trading ligado (o 1º cálculo demora ~30s) |
| App não abre no celular | Tailscale desligado no Android, ou URL errada |
| Pediu token de novo / 401 | Token do `.env` diferente do que você colou (limpe os dados do site no Chrome e cole de novo) |
| `git clone` “not found” | Você ainda não foi adicionado como colaborador do repositório |
