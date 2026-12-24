# VpnUltra

Coloca este Home Assistant na VpnUltra. As máquinas da VPN passam a abrir o painel pelo IP `10.77.x.x`.

## Como ligar

1. No painel da TI, abra **VpnUltra > Convites**, dê um nome (exemplo: `casa-homeassistant`) e gere o código.
2. Aqui, na aba **Configuração**, cole o código, o **endereço do servidor** e o **pin** (a TI informa os dois) e salve.
   No pacote baixado direto da TI, endereço e pin já vêm prontos: deixe os dois vazios.
3. Na aba **Informações**, ligue **Iniciar na inicialização** e clique em **Iniciar**.
4. Na aba **Registro** deve aparecer `conectado`, com o nome e o IP deste Home Assistant.

O código vale uma vez. Depois do cadastro ele não é mais usado: reiniciar ou atualizar não pede outro.

## Bom saber

- **Quem acessa o quê:** com a rede aberta, as máquinas da VPN alcançam todas as portas deste Home Assistant, e ele
  alcança as máquinas. Para limitar, use o interruptor "Ver as outras máquinas da VPN" no detalhe dele no painel da TI.
- **Só este aparelho entra na VPN.** Os outros equipamentos da casa não ficam acessíveis por ela.
- **Use o IP**, e não o nome `.ultra`: este aplicativo não mexe no DNS do Home Assistant.
- **HTTPS:** se o painel usa certificado do Duck DNS, abrir pelo IP mostra um aviso de certificado no navegador.
- **Porta:** usa a UDP 51830, para conviver com o aplicativo WireGuard. Não é preciso abrir porta no roteador.

## Mensagens do registro

| Mensagem | O que fazer |
|---|---|
| falta o endereço do servidor ou o pin | Preencha os dois na aba Configuração e reinicie |
| falta o código de convite | Cole o código na aba Configuração e reinicie o aplicativo |
| código de convite inválido, vencido ou já usado | Gere outro no painel da TI |
| aguardando aprovação da TI | Aprove o aparelho no painel |
| removido pela TI | O aparelho foi tirado da VPN: gere outro código para voltar |
| sem contato com o servidor | Confira a internet da casa e o servidor da TI |
