# Setup — instalar o FM App

No fim você tem o app instalado no celular, mostrando os painéis e a conta do
MT5 ao vivo, acessível de qualquer lugar, e se atualizando sozinho quando sair
versão nova. Cada instalação é **independente**: própria máquina, própria conta
MT5, próprio token — nada é compartilhado entre instâncias.

Cobre **Windows** ou **Linux** (via Wine) no PC, e **Android** ou **iPhone** no
celular. Siga na ordem; cada passo depende do anterior.

> Quer rodar numa **VPS** (24/7, sem depender do seu PC ligado)? Veja
> `docs/vps.md` — mesma coisa, com display virtual (Xvfb) no lugar do monitor.

## Antes de começar

- [ ] Um **PC** (Windows ou Linux) que fique ligado enquanto você usa o app —
      é ele que roda o MT5 e o servidor.
- [ ] **MetaTrader 5** instalado e logado na sua conta/corretora.
- [ ] Um **celular** (Android com Chrome, ou iPhone com Safari).
- [ ] Acesso ao repositório no GitHub (`git clone` funcionando).

---

## 1. Baixar o código

**Windows:** instale o Git (https://git-scm.com/download/win) e o Python 3
(https://www.python.org/downloads/ — marque *“Add python.exe to PATH”*). Depois,
no Prompt de Comando (`Win` → `cmd`):

```bat
cd %USERPROFILE%\Documents
git clone https://github.com/rhuancoelhobr7/fm-app.git
```

**Linux:** precisa de `git` e Python. Esta máquina usa `uv` (não tinha
`python3-venv`):

```bash
cd ~/Documentos
git clone https://github.com/rhuancoelhobr7/fm-app.git
```

---

## 2. Preparar o MT5

1. No MT5: **Arquivo → Abrir Pasta de Dados** → entre na pasta **MQL5**.
2. Copie do projeto (`fm-app/mql5/...`) pra dentro dela:
   - `Include/StateExport.mqh` → `MQL5\Include\`
   - os 3 indicadores `Indicators/*_EXP.mq5` → `MQL5\Indicators\`
   - `Services/AccountExport.mq5` → `MQL5\Services\`
   - `Experts/OrderBridge.mq5` → `MQL5\Experts\`
3. Compile os 5 arquivos (**0 errors** esperado):
   - **Windows:** abra cada um no MetaEditor (F4) e compile (F7).
   - **Linux/Wine:** `cd ".../MetaTrader 5" && wine MetaEditor64.exe /portable /compile:"MQL5\Indicators\X.mq5" /log` (um por vez; log sai em UTF-16LE).
4. Arraste os **3 indicadores _EXP** pra um gráfico (substituem os originais —
   mesmo visual, só passam a exportar).
5. Inicie o serviço da conta: Navegador (Ctrl+N) → **Serviços → AccountExport →
   botão direito → Adicionar serviço → OK**. Roda sem gráfico.
6. Para executar ordens: arraste o Expert **OrderBridge** pra um gráfico e
   deixe o **Algo Trading** ligado (verde). (Pule se só quer ver os painéis.)
   Já usava o OrderBridge? **Recompile e re-anexe** — o alvo manual em pips e o
   modo sem stop loss (linhas *Alvo* e *Stop* no card Execução) só funcionam a
   partir da versão 1.10 do EA; com o `.ex5` antigo o plano sai sempre com SL
   e alvo do orçamento, ignorando as duas opções.
7. **Anote o caminho** da pasta de dados + `\MQL5\Files\app_state` — o backend
   vai precisar. Ex.: `...\MetaQuotes\Terminal\<código>\MQL5\Files\app_state`
   (Linux/Wine: `~/.wine/drive_c/Program Files/MetaTrader 5/MQL5/Files/app_state`).

> O MT5 precisa ficar **aberto** pra exportar. Coloque-o na inicialização.

---

## 3. Subir o servidor (backend)

**Windows:**
```bat
cd %USERPROFILE%\Documents\fm-app\backend
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env
```

**Linux:**
```bash
cd ~/Documentos/fm-app/backend
uv venv .venv
uv pip install -p .venv/bin/python -r requirements-dev.txt
cp .env.example .env
```

Edite o `.env`:

- `MT5_FILES_DIR=` → o caminho do **passo 2.7** (a pasta `...\app_state`).
- `API_TOKEN=` → gere um token só seu e **guarde** (vai no celular):
  `python -c "import secrets;print(secrets.token_urlsafe(32))"`
- `MOCK=0`.
- `EXEC_ENABLED=0` por enquanto (só dry-run; `1` habilita executar ordens).

Rodar:
- **Windows:** dois cliques em `backend\run.bat` (deixe a janela aberta).
  Autostart: `Win+R` → `shell:startup` → coloque um atalho do `run.bat`.
- **Linux:** serviço systemd (sobe com a sessão, reinicia sozinho):
  ```bash
  cp ~/Documentos/fm-app/deploy/fm-app.service ~/.config/systemd/user/
  systemctl --user daemon-reload && systemctl --user enable --now fm-app.service
  ```

Teste no PC: `http://localhost:8420` → cole o token → painéis ao vivo.

---

## 3b. Vários terminais (opcional)

**Por que é assim:** um terminal MT5 fica logado em **uma** conta só, e o app só
espelha o que os terminais **exportam pra arquivos**. Então tudo aqui é a mesma
ideia: **N terminais**, cada um num **prefixo Wine próprio** (instalação portátil
isolada), exportando pra sua própria pasta `MQL5\Files\app_state`. O app só
escolhe **de qual pasta** ler — nunca fala com a corretora. Com os terminais
**subindo sozinhos** (autostart, mais abaixo), você não abre MT5 na mão.

Isso serve pra duas coisas diferentes:

**1. Várias contas no seletor** — um terminal por conta, com os `_EXP` +
`AccountExport` (+ `OrderBridge`) em cada um. Trocar de conta no app é
instantâneo.

**2. Uma conta com os papéis separados** — os **dados** vindo de um terminal e
as **ordens** indo pra outro:

```
terminal A (broker com histórico bom)     terminal B (onde está o dinheiro)
  3 indicadores _EXP                        AccountExport + OrderBridge
  → css/ifm/atr do app                      → conta, posições, dia, ordens
                     \                     /
                      conta "conta1" no app
```

É o caso de quando a corretora onde você opera tem histórico curto (ou símbolos
ruins) pros indicadores: no `accounts.json` a conta ganha `data_dir` (terminal
A) e `trade_dir` (terminal B) no lugar do `files_dir` único. Como montar está em
*Papéis separados*, logo abaixo.

> **Um porém que vale saber antes:** o alvo do modo *Orçamento* é calculado
> **pelo EA, no terminal de execução** (o `OrderBridge` replica o cálculo do
> ATR com os dados que **ele** tem). O painel ATR do app mostra os números do
> terminal de **dados**. Se os dois brokers tiverem históricos bem diferentes,
> os dois números não vão bater — o painel é referência, quem dimensiona a
> ordem é o EA. Pra alvo previsível nesse cenário, use o modo **Manual** (pips
> fixos), que não depende do orçamento.

### Já tem os terminais instalados? Só aponte o app pra eles

```bash
python3 deploy/add_account.py --discover          # mostra o que achou
python3 deploy/add_account.py --discover --write  # registra no accounts.json
```

Ele varre os prefixos Wine (`~/.wine`, `~/.wine-*`) atrás de MT5 instalado e,
lendo o `account_state.json` de cada um, diz **de qual conta cada terminal está
exportando** — daí o rótulo do seletor já sai pronto (`BrokerA-Live -
5053103025`). O id vem do nome do prefixo: `~/.wine` → `main`,
`~/.wine-brokerB` → `brokerB`. Prefixo em outro lugar? Passe o caminho:
`--discover /disco2/mt5-prod`.

Terminal que aparece sem conta é sinal de que falta anexar os `_EXP`/o serviço
`AccountExport` nele — o texto do próprio comando diz qual dos dois casos é.
Contas que já estão no `accounts.json` não são tocadas (só com `--force`).
Depois: `systemctl --user restart fm-app`.

### Só a corretora de execução, aproveitando o terminal que já roda

É o caso mais comum: o MT5 de hoje continua entregando os indicadores, e a
conta da corretora entra **só pra executar ordem**. Um comando:

```bash
deploy/mt5-add-account.sh corretora "Corretora X" --role trade --data-from main
```

O `--data-from` diz de onde vem a outra metade da conta (`css/ifm/atr`) — aqui,
do que a conta `main` já lê. Ele aceita o **id de uma conta do
`accounts.json`**, o id de um terminal do `--discover`, o prefixo Wine ou a
pasta `app_state` direto. Com isso a conta **já entra registrada** e aparece no
seletor do topo do app assim que o backend reiniciar
(`systemctl --user restart fm-app`) — sem o terceiro comando da seção seguinte.

Sobra a GUI de sempre nesse terminal novo: logar na corretora marcando *salvar
senha*, iniciar o serviço `AccountExport` e arrastar o EA `OrderBridge` pra um
gráfico com **Algo Trading ligado**. Indicador nenhum é anexado aqui — ele não
os recebeu.

Antes da primeira ordem de verdade: `EXEC_ENABLED=1` no `backend/.env` (com `0`
o app só faz *dry-run*, que é o padrão de propósito), kill switch desligado, e
uma conferida no **Config**: a conta tem que aparecer conectada e com o login
**desta** corretora. O contrário — dados na corretora nova, ordens no terminal
antigo — é `--role data --trade-from <id>`.

> O alvo do modo *Orçamento* é calculado pelo EA **no terminal de execução**;
> se o histórico da corretora for bem diferente do broker dos indicadores, o
> painel ATR e a ordem não vão bater. É o porém do começo desta seção.

### Papéis separados: dados num terminal, ordens no outro

Os dois terminais novos, do zero — três comandos:

```bash
deploy/mt5-add-account.sh dados "Broker A (dados)"     --role data
deploy/mt5-add-account.sh exec  "Broker B (execução)"  --role trade
python3 deploy/add_account.py conta1 "Conta real" --data-dir dados --trade-dir exec
```

O `--role` muda **o que é copiado e o que você anexa** em cada terminal:

| papel | recebe | você anexa |
|---|---|---|
| `data` | os 3 indicadores `_EXP` | os 3 `_EXP` num gráfico |
| `trade` | `AccountExport` + `OrderBridge` | o serviço `AccountExport` e o EA (Algo Trading ligado) |
| `both` (default) | tudo | tudo |

Um terminal `data` ou `trade` sozinho é **metade** de uma conta — por isso eles
não entram no `accounts.json` na hora; quem cria a conta é o terceiro comando,
ligando os dois (ou o `--data-from`/`--trade-from` da seção acima, quando a
outra metade já existe). O `--data-dir`/`--trade-dir` aceitam o **id** do
terminal (o que você usou no `--role`), o **id de uma conta já registrada** (a
pasta do papel pedido), o caminho do prefixo Wine, ou a pasta `app_state`
direto. Os dois andam juntos: passar só um é erro, senão a conta ficaria sem
um dos papéis.

No app não muda nada visualmente — o card **Conta** e o **Dia** vêm do terminal
de execução, os painéis CSS/IFM/ATR vêm do de dados. Se um dos dois cair, só a
parte dele fica `DESATUALIZADO`.

### Jeito rápido pra um terminal NOVO: um comando

```bash
deploy/mt5-add-account.sh brokerB "Broker B - 7788990"
```

Ele faz sozinho: cria o prefixo `~/.wine-brokerB`, instala o MT5 nele (baixa o
instalador se preciso — só aceite o caminho padrão na janela), copia **e
compila** os `.mq5` deste repo, acrescenta a conta no `backend/accounts.json`
(sem tocar nas que já estão lá) e deixa o terminal subindo
sozinho — autostart do desktop, ou serviço systemd se a máquina for headless.

Sobra a parte que é GUI e só você pode fazer: **logar na corretora** marcando
*salvar senha*, e **anexar** os 3 `_EXP` num gráfico + iniciar o serviço
`AccountExport` (+ `OrderBridge`, se for executar ordens nessa conta). Depois,
`systemctl --user restart fm-app` e a conta aparece no seletor do app.

Variáveis úteis: `FM_PREFIX` (outro caminho de prefixo), `SKIP_INSTALL=1` /
`SKIP_COMPILE=1` (MT5 já instalado / compilar depois), `FM_AUTOSTART=`
`desktop|systemd|headless|none`.

> O `accounts.json` é a sua configuração de verdade: o script grava atômico,
> com backup `.bak`, e **recusa** mexer numa conta que já existe (só com
> `--force`, e ainda assim preservando os campos que ele não conhece).

### Passo a passo na mão (ou pra entender o que o script fez)

1. **Crie um prefixo Wine só pra 2ª conta** e instale o MT5 nele (não mexe no
   `~/.wine` da 1ª):
   ```bash
   WINEPREFIX="$HOME/.wine-brokerB" wine mt5setup.exe
   ```
   Logue esse MT5 no **Broker B** e marque **salvar senha** (reconecta sozinho).
2. **Anexe os exporters** nesse MT5 (igual ao passo 2): os 3 `_EXP` num gráfico +
   o serviço `AccountExport` (+ `OrderBridge` se for executar). Ele lembra os
   anexos por perfil — voltam sozinhos a cada boot.
3. **Anote o `files_dir`** desse prefixo:
   `~/.wine-brokerB/drive_c/Program Files/MetaTrader 5/MQL5/Files/app_state`.
4. **Aponte o backend** — crie `backend/accounts.json` (copie de
   `accounts.example.json`) com uma entrada por conta: `id`, `label` (aparece no
   seletor) e `files_dir` (a pasta acima). Sem esse arquivo, roda conta única a
   partir de `MT5_FILES_DIR`.

### Auto-start (pra a troca ser só no app)

Você **loga na mão** num desktop → o mais simples/confiável é o **autostart do
desktop** (roda depois que a sessão gráfica subiu, com `DISPLAY` pronto). Um
arquivo por conta:

```bash
mkdir -p ~/.config/autostart
cp ~/Documentos/fm-app/deploy/mt5-autostart.desktop.example \
   ~/.config/autostart/mt5-brokerB.desktop
# edite dentro dele: o caminho do repo e o prefixo Wine (ex.: ~/.wine-brokerB).
# repita p/ a 1ª conta (aponte pro prefixo dela, ex.: ~/.wine).
```

O `.desktop` chama `deploy/mt5-launch.sh <WINEPREFIX>`, que sobe o terminal em
modo `/portable`. A partir daí: liga o PC → você loga → os MT5 sobem sozinhos e
exportam → você só clica no seletor do app.

> **Alternativa (auto-reinício):** `deploy/mt5-terminal@.service` é um serviço
> systemd `--user` por conta (`Restart=on-failure`). A instância é o sufixo do
> prefixo — `mt5-terminal@brokerB` → `~/.wine-brokerB` (nomeie os prefixos
> `~/.wine-<id>`). `systemctl --user enable --now mt5-terminal@brokerB`.

> **Poréns:** cada MT5 come ~algumas centenas de MB (N contas = ~N× RAM/CPU); e o
> MT5 é gráfico — num PC **headless** (sem monitor) precisaria de um display
> virtual (Xvfb). Num PC com desktop, roda minimizado, de boa.

## 4. Acesso de qualquer lugar (Tailscale)

Rede privada só sua entre o PC e o celular — nada exposto à internet pública.

1. Instale o Tailscale no **PC** e faça login (conta grátis).
2. Habilite o HTTPS/Serve na sua conta (uma vez): **https://login.tailscale.com/f/serve**.
3. Publique o servidor com HTTPS:
   ```
   tailscale serve --bg --https=443 localhost:8420
   tailscale serve status      # mostra a sua URL https://SEU-PC.SEU-TAILNET.ts.net
   ```
   Anote a URL.
4. Instale o Tailscale no **celular**, logue na **mesma conta**, deixe conectado.

Como o backend escuta em `127.0.0.1`, o Tailscale é a única porta de entrada.

---

## 5. Instalar no celular

Com o Tailscale do celular **ligado**, abra a sua URL (`https://SEU-PC...ts.net`)
e cole o **token**. Os painéis aparecem. Então:

- **Android (Chrome):** menu **⋮** → **Instalar app** (ou “Adicionar à tela inicial”).
- **iPhone (Safari):** **Compartilhar** → **Adicionar à Tela de Início**.

Vira um ícone próprio, abre em tela cheia, e o token fica salvo.

---

## 6. Atualização automática (opcional, recomendado)

O app se atualiza sozinho quando sai versão nova (merge no `master` → sua
máquina pega em ~2 min). Regras do updater: `--ff-only` (nunca sobrescreve
commit local), reinicia só o backend, **não mexe no MT5** (se um `.mq5` mudar,
ele avisa — recompile e re-anexe à mão).

**Windows** — o `run.bat` roda com `--reload`, então basta puxar do git:
```bat
schtasks /create /tn "FM App Update" /sc minute /mo 2 /f ^
  /tr "%USERPROFILE%\Documents\fm-app\deploy\update.bat"
```
Pausar: `schtasks /change /tn "FM App Update" /disable`.

**Linux** — timer systemd:
```bash
cp ~/Documentos/fm-app/deploy/fm-app-update.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now fm-app-update.timer
```
Pausar: `systemctl --user stop fm-app-update.timer`.

> Trading ao vivo + auto-update: um bug mergeado chega automático. As travas da
> execução (kill switch, dry-run, confirmação) impedem disparo automático de
> ordem, mas revise os merges; na dúvida, pause o updater antes de operar.

---

## Deu ruim? (rápidos)

| Sintoma | O que ver |
|---|---|
| Painéis “sem dados” | Indicadores _EXP não estão num gráfico, ou `MT5_FILES_DIR` errado |
| Painel “DESATUALIZADO” | MT5 fechado, ou mercado fechado (CSS/ATR param de recalcular) |
| Conta “offline” | Serviço AccountExport não iniciado, ou MT5 fechado |
| Execução “EA não respondeu” | OrderBridge não está num gráfico com Algo Trading ligado (1º cálculo ~30s) |
| App não abre no celular | Tailscale desligado, ou URL errada |
| `tailscale serve` “not enabled” | Habilitar o Serve no admin (passo 4.2) |
| Pediu token / 401 | Token do `.env` ≠ o que você colou (limpe os dados do site e cole de novo) |
| `git clone` “not found” | Sem acesso ao repositório (peça para ser adicionado) |
