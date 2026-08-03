# Rodar numa VPS (Linux headless)

Mesmo app do `docs/setup.md`, só que a máquina que fica ligada 24/7 é uma VPS
em vez do seu PC. Vantagem: não depende do seu PC ligado nem da sua internet.
Preço: a VPS não tem monitor, e o **MT5 é um app gráfico** — então a gente dá a
ele um **display virtual** (Xvfb) e, quando precisa mexer na mão, entra por VNC
num túnel SSH.

Nada muda no app nem no backend: continua sendo o MT5 escrevendo os JSONs em
`MQL5\Files\app_state` e o FastAPI lendo. Só o "onde" muda.

## Antes de começar

- [ ] **VPS Debian 12 ou Ubuntu 22.04/24.04**, mínimo **2 vCPU / 4 GB RAM /
      30 GB** para 1 terminal. Cada MT5 come ~500 MB–1 GB; some ~1 GB por conta
      extra. Menos que 2 GB não roda MT5 confortável.
- [ ] **Região perto do servidor da sua corretora** (normalmente Londres,
      Amsterdã ou Nova York). Isso importa mais para a fase 3 (execução) do que
      para os painéis, mas escolher certo é de graça.
- [ ] Um **usuário normal** (não root) com sudo. Tudo roda por ele:
      ```bash
      adduser fm && usermod -aG sudo fm && su - fm
      ```
- [ ] Um cliente **VNC** na sua máquina (Remmina, TigerVNC, RealVNC…), só para
      a instalação e para mexer no MT5 depois.

> **Não abra portas.** A regra do projeto continua: a única entrada é o
> Tailscale. Na VPS isso é mais importante ainda, porque ela tem IP público —
> deixe o firewall só com SSH (ou nem isso, se você entrar pelo Tailscale).

---

## 1. Clonar e rodar o setup

```bash
git clone https://github.com/rhuancoelhobr7/fm-app.git ~/fm-app
~/fm-app/deploy/vps-setup.sh
```

O script (`deploy/vps-setup.sh`, idempotente — pode rodar de novo) faz:

1. instala pacotes: `wine`, `xvfb`, `x11vnc`, `openbox`, `git`, `python3`;
2. liga o **linger** (`loginctl enable-linger`) — sem isso os serviços
   `systemctl --user` morrem quando você fecha o SSH;
3. cria a venv do backend e instala as deps;
4. cria `backend/.env` com um `API_TOKEN` aleatório, `MOCK=0` e o
   `MT5_FILES_DIR` já apontando para o prefixo Wine da conta;
5. instala e liga os serviços `fm-app` (backend), `fm-xvfb` (display) e
   `fm-app-update.timer` (auto-deploy).

No fim ele imprime o token e o que falta fazer à mão. Guarde o token — é ele
que você cola no celular.

```bash
grep API_TOKEN ~/fm-app/backend/.env      # ver de novo depois
```

Uma conta = um prefixo Wine. O default é `main` (`~/.wine-main`); para outra,
rode com `FM_ACCOUNT=brokerB ~/fm-app/deploy/vps-setup.sh`.

---

## 2. Ver a tela da VPS (VNC por túnel SSH)

O display virtual `:99` já está no ar (serviço `fm-xvfb`). Para enxergá-lo:

```bash
# na VPS
systemctl --user start fm-x11vnc

# na SUA máquina
ssh -L 5900:localhost:5900 fm@<ip-da-vps>
```

Com o túnel aberto, aponte o cliente VNC para `localhost:5900`. Você vê uma
tela cinza (openbox) — é ali que o MT5 vai aparecer.

O x11vnc escuta **só em 127.0.0.1**, então só passa pelo túnel. Ele não é
habilitado no boot de propósito: **ligue quando for mexer, desligue depois**
(`systemctl --user stop fm-x11vnc`).

---

## 3. Instalar e logar o MT5

Baixe o instalador da sua corretora (ou o da MetaQuotes) e rode dentro do
prefixo da conta:

```bash
curl -L -o ~/mt5setup.exe https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe
WINEPREFIX=$HOME/.wine-main DISPLAY=:99 wine ~/mt5setup.exe
```

Acompanhe pelo VNC. Deixe o caminho padrão (`C:\Program Files\MetaTrader 5`) —
é dele que sai o `files_dir`. Na primeira vez o Wine pode pedir para baixar o
**Mono**; aceite.

Depois, no MT5 (ainda pelo VNC): **logue na conta** e marque **salvar senha**,
para ele reconectar sozinho a cada boot.

> Se o instalador reclamar de 32 bits, confira que o `dpkg --add-architecture
> i386` do setup passou (`dpkg --print-foreign-architectures`).

---

## 4. Exporters (igual ao setup normal)

Siga o **passo 2 do `docs/setup.md`** — copiar `Include/`, `Indicators/*_EXP`,
`Services/AccountExport`, `Experts/OrderBridge` para a pasta `MQL5` do
terminal, compilar, anexar. Só lembre de colocar o `DISPLAY` e o `WINEPREFIX`
em tudo que for `wine`:

```bash
export WINEPREFIX=$HOME/.wine-main DISPLAY=:99
MT5="$WINEPREFIX/drive_c/Program Files/MetaTrader 5"
cp ~/fm-app/mql5/Include/StateExport.mqh   "$MT5/MQL5/Include/"
cp ~/fm-app/mql5/Indicators/*_EXP.mq5      "$MT5/MQL5/Indicators/"
cp ~/fm-app/mql5/Services/AccountExport.mq5 "$MT5/MQL5/Services/"
cp ~/fm-app/mql5/Experts/OrderBridge.mq5   "$MT5/MQL5/Experts/"

cd "$MT5"
wine MetaEditor64.exe /portable /compile:"MQL5\Indicators\CSS_EXP.mq5" /log
# ... um por vez (dois em paralelo colidem); log sai em UTF-16LE
```

Pelo VNC: arraste os 3 `_EXP` para um gráfico e inicie o serviço
**AccountExport** (Ctrl+N → Serviços → botão direito → Adicionar serviço).

---

## 5. Deixar o terminal subindo sozinho

```bash
systemctl --user enable --now mt5-headless@main     # ~/.wine-main
systemctl --user stop fm-x11vnc                     # desliga o VNC
```

`mt5-headless@.service` é a versão VPS do `mt5-terminal@.service`: em vez de
esperar uma sessão gráfica, ele depende do `fm-xvfb.service` e reinicia sozinho
se o terminal cair (`Restart=always`). A instância é o sufixo do prefixo:
`mt5-headless@brokerB` → `~/.wine-brokerB`.

Mais de uma conta? Repita os passos 3–5 com outro `FM_ACCOUNT`/prefixo e crie o
`backend/accounts.json` (ver `docs/setup.md` §3b). Todos os terminais
compartilham o mesmo display `:99`, então um VNC só mostra todos.

---

## 6. Tailscale e o celular

Igual ao `docs/setup.md` §4–5:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale serve --bg --https=443 localhost:8420
tailscale serve status        # sua URL https://<vps>.<tailnet>.ts.net
```

O backend escuta em `127.0.0.1` (o serviço força `--host 127.0.0.1`), então o
Tailscale é a única porta de entrada. Firewall recomendado:

```bash
sudo ufw allow 22/tcp && sudo ufw --force enable
```

Depois é só abrir a URL no celular, colar o token e adicionar à tela de início.

---

## Operação do dia a dia

```bash
systemctl --user status fm-app mt5-headless@main    # o que está no ar
journalctl --user -u fm-app -f                      # log do backend
journalctl --user -u fm-app-update -n 50            # o que o auto-deploy fez
systemctl --user restart mt5-headless@main          # reiniciar o terminal
```

O auto-update (`fm-app-update.timer`, a cada 2 min) vale igual na VPS: puxa do
GitHub, reinicia só o backend, e **nunca** mexe no MT5 — se um `.mq5` mudar,
ele só avisa no log e você recompila/re-anexa pelo VNC.

Reboot da VPS: com o linger ligado, `fm-xvfb`, `fm-app`, o timer e o
`mt5-headless@` sobem sozinhos, e o MT5 reconecta com a senha salva. Não
precisa entrar por SSH.

## Deu ruim?

| Sintoma | O que ver |
|---|---|
| Serviços morrem ao fechar o SSH | `loginctl enable-linger $USER` não passou |
| VNC não conecta | `systemctl --user status fm-x11vnc` e se o túnel SSH está aberto |
| MT5 não abre / janela some | `journalctl --user -u mt5-headless@main -n 50`; conferir se `fm-xvfb` está ativo |
| Painéis "sem dados" | `_EXP` não anexados, ou `MT5_FILES_DIR` ≠ pasta do prefixo em uso |
| Conta "offline" | serviço AccountExport não iniciado, ou MT5 desconectado da corretora |
| MT5 fecha sozinho / VPS lenta | RAM curta — veja `free -h`; 1 terminal por 1 GB é o piso |
| Wine reclama de 32 bits | `sudo dpkg --add-architecture i386 && sudo apt update` |
