# Gemini Live

Converse por voz com o Gemini, em tempo real, e controle a casa. Dá para interromper no meio da fala.

## Como ligar

1. Em **Configurações > Dispositivos e serviços**, tenha a integração **Model Context Protocol Server**, com
   **Device control** marcado.
2. Crie uma chave em [aistudio.google.com/api-keys](https://aistudio.google.com/api-keys) e cole na aba **Configuração**.
3. Inicie o aplicativo e ligue **Mostrar na barra lateral**.
4. Abra **Gemini Live**, toque no microfone e fale. O navegador pede permissão na primeira vez.

O microfone só funciona com o Home Assistant aberto por **https** ou pelo aplicativo do celular.

## O que ele alcança

- Só os aparelhos expostos em **Configurações > Assistentes de voz > Expor**. Ele não muda automações nem configurações.
- Portões, fechaduras e alarmes: ele é instruído a pedir confirmação, mas isso depende da IA obedecer. Para garantir que
  ele nunca acione, tire o aparelho da lista de expostos.

## Privacidade e custo

- O som do microfone vai para o Google enquanto a conversa está aberta. No nível gratuito, o Google pode usar o conteúdo
  para melhorar os produtos dele.
- A conversa fecha sozinha após 3 minutos sem fala.
- A chave do Gemini não vai para a página nem para o registro.
