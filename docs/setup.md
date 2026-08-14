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

## 3b. Várias contas (opcional)

**Por que é assim:** um terminal MT5 fica logado em **uma** conta só, e o app só
espelha o que os terminais **exportam pra arquivos**. Então, pra ver/alternar N
contas, roda **N terminais** — um por conta, cada um num **prefixo Wine próprio**
(instalação portátil isolada), com os `_EXP` + `AccountExport` (+ `OrderBridge`),
exportando pra sua própria pasta `MQL5\Files\app_state`. O app só troca **de qual
pasta** ler — não fala com a corretora. Uma vez que os terminais **sobem sozinhos**
(abaixo), trocar de conta vira 100% no app; você não abre MT5 na mão.

### Jeito rápido: um comando

```bash
deploy/mt5-add-account.sh brokerB "Broker B - 7788990"
```

Ele faz sozinho: cria o prefixo `~/.wine-brokerB`, instala o MT5 nele (baixa o
instalador se preciso — só aceite o caminho padrão na janela), copia **e
compila** os `.mq5` deste repo, acrescenta a conta no `backend/accounts.json`
(sem tocar nas que já estão lá, inclusive senhas) e deixa o terminal subindo
sozinho — autostart do desktop, ou serviço systemd se a máquina for headless.

Sobra a parte que é GUI e só você pode fazer: **logar na corretora** marcando
*salvar senha*, e **anexar** os 3 `_EXP` num gráfico + iniciar o serviço
`AccountExport` (+ `OrderBridge`, se for executar ordens nessa conta). Depois,
`systemctl --user restart fm-app` e a conta aparece no seletor do app.

Variáveis úteis: `FM_PREFIX` (outro caminho de prefixo), `SKIP_INSTALL=1` /
`SKIP_COMPILE=1` (MT5 já instalado / compilar depois), `FM_AUTOSTART=`
`desktop|systemd|headless|none`.

> Repare que `accounts.json` guarda senha quando você usa o §3c: o script grava
> atômico, com backup `.bak`, permissão `600`, e **recusa** mexer numa conta que
> já existe (só com `--force`, e ainda assim preservando os campos que ele não
> conhece).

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

## 3c. Trocar a conta DENTRO do MT5 pelo app (opcional)

O §3b acima roda **um terminal por conta** — é o jeito recomendado: a troca no
app é instantânea e todas as contas ficam exportando ao mesmo tempo. Se RAM/CPU
não permitir (VPS apertada, muitas contas), dá pra ter **um terminal só** e
mandar o app **religá-lo** em outra conta: um botão no card **Conta**.

A troca tem **dois caminhos**, nesta ordem:

1. **Rápido (segundos):** o backend loga no terminal que já está aberto, pelo
   próprio diálogo de login do MT5 (automação de teclado, `xdotool`). Gráficos,
   histórico e indicadores **não** recarregam — só a conexão troca.
2. **Restart (minutos):** se o login pela tela não confirmar, o terminal é
   fechado e reaberto na conta nova. Aí os indicadores reaquecem do zero
   (`SE_Preload` dos 28 pares) e o app fica alguns minutos mostrando números
   velhos marcados como `DESATUALIZADO`.

O caminho 1 depende do idioma/versão do MT5 (ver *Ajustando o caminho rápido*
abaixo); o 2 é a rede de segurança e sempre funciona. Nos dois, posições
abertas continuam abertas na corretora, mas ficam sem o EA `OrderBridge`
enquanto o MT5 não voltar. Por isso a troca nunca é automática: é o botão,
com confirmação.

> Só Linux/Wine (é como o MT5 roda aqui). Não existe API de login em MQL5 —
> a única forma de trocar a conta de um terminal é reiniciá-lo com
> `/config:` (é exatamente o que o backend faz).

### Passo a passo

1. **Uma entrada no `accounts.json` por conta**, todas apontando pro **mesmo**
   `files_dir` e `wine_prefix` (é o mesmo terminal), cada uma com o seu
   `login`/`server` — copie o formato das contas `c1`/`c2` do
   `accounts.example.json`:
   ```json
   {
     "id": "c1", "label": "Broker C - conta 1",
     "files_dir": "/home/rhuan/.wine-brokerC/drive_c/Program Files/MetaTrader 5/MQL5/Files/app_state",
     "wine_prefix": "/home/rhuan/.wine-brokerC",
     "login": 1111111, "server": "BrokerC-Live", "password_env": "FM_PW_C1"
   }
   ```
   O `server` é o nome exato que aparece no MT5 (Arquivo → Abrir conta).
2. **Senhas no `backend/.env`** (que está no `.gitignore`), com o nome que você
   pôs em `password_env`:
   ```
   FM_PW_C1=senha-da-conta-1
   FM_PW_C2=senha-da-conta-2
   ```
   (Dá pra pôr `"password": "..."` direto no `accounts.json` — ele também é
   gitignored —, mas o `.env` é o lugar padrão dos segredos aqui.)
3. **Reinicie o backend** (`systemctl --user restart fm-app`) e abra o app.
   Escolha no seletor uma conta que não seja a que está logada: o card
   **Conta** mostra *“… não está no ar”* e o botão **Entrar nesta conta no
   MT5**. Confirme e acompanhe — *fechando o terminal → abrindo o MT5 →
   conectando e reaquecendo*. Quando o `AccountExport` reportar o login novo,
   o aviso some sozinho e os painéis voltam.

### Ajustando o caminho rápido (`xdotool`)

O roteiro de teclas default é o do **MT5 em inglês**: `Alt+F` abre o menu
*File*, `L` escolhe *Login to Trade Account*, e o diálogo abre com o foco no
campo Login — daí é `login`, Tab, senha, Tab, servidor, Enter. **Em português
o atalho do menu muda** (é a letra sublinhada de *Arquivo* e do item de login),
então quase sempre você vai precisar ajustar uma vez.

Como descobrir o seu: abra o MT5, aperte `Alt` e veja as letras sublinhadas no
menu — a de *Arquivo* é o seu `key:alt+<letra>`, e a do item de login é o
`key:<letra>` seguinte. Depois escreva o roteiro no `.env`:

```
SWITCH_UI_SEQ=key:alt+a sleep:400 key:c sleep:900 type:{login} key:Tab pass key:Tab type:{server} sleep:300 key:Return
```

Verbos: `key:<tecla>` (sintaxe do `xdotool key`), `type:<texto>` (com
`{login}` e `{server}`), `pass` (a senha, entregue por stdin — nunca aparece
num `ps`) e `sleep:<ms>`. Se o seu diálogo tiver a ordem dos campos diferente,
é só reordenar — nenhuma linha de código muda.

Para testar sem adivinhar: com o MT5 aberto, rode as teclas na mão e veja onde
para (`DISPLAY=:99` na VPS; sem `DISPLAY=` no desktop):

```bash
xdotool search --class terminal64.exe          # tem que achar a janela
xdotool key --clearmodifiers alt+a             # abriu o menu Arquivo?
```

Enquanto o roteiro estiver errado, **nada quebra**: o app espera
`SWITCH_UI_TIMEOUT_S` (60s), não vê o login novo e cai no restart sozinho. Se
não quiser nem a tentativa, `SWITCH_UI=0`.

> **Não mexa no teclado/mouse durante a troca** (são ~2 segundos). As teclas
> vão pelo XTEST, que segue o foco — o app reativa a janela do MT5 antes de
> digitar (e de novo antes da senha), mas se você trocar de janela no meio, o
> resto do roteiro vai pra onde o foco estiver.
>
> Na VPS isso não é problema: o MT5 tem um display virtual só pra ele.

### Detalhes que importam

- **Enquanto a conta escolhida não é a logada**, o app **não** mostra
  equity/posições/fechados: o `account_state.json` é de quem está no ar, e
  esses números são da vizinha. Pelo mesmo motivo, montar/executar/fechar cesta
  fica bloqueado nessa conta (a ordem cairia na conta errada).
- **A senha nunca fica no disco**: o backend escreve um `.ini` temporário
  (`<wine_prefix>/drive_c/fm_login.ini`, permissão `600`) só pro terminal ler
  no start, e o apaga assim que o login confirma (ou falha).
- **Instale o `xdotool`** se for usar o caminho rápido (`sudo apt install
  xdotool`). O `deploy/vps-setup.sh` já instala. Sem ele, o app não tenta o
  atalho — vai direto no restart.
- **Desligar o recurso**: `SWITCH_ENABLED=0` no `.env` some com o botão. Sem
  `login`/`server`/senha no `accounts.json`, ele também não aparece (é o
  comportamento de quem só usa o §3b).
- **Não confirmou o login?** O aviso vira *“o terminal subiu mas o
  AccountExport não reportou o login …”*. Quase sempre é senha/servidor
  errados no `accounts.json`, ou o serviço `AccountExport` não anexado naquele
  terminal — abra o MT5 (ou o VNC, na VPS) e veja em que estado ele parou.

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
