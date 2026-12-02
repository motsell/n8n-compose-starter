# Atualização do n8n para 3.4.2 com Docker e PostgreSQL: teste de restauração

2 de dezembro de 2026 · MOTSELL Engineering

Se você mantém o n8n em uma VPS, vale testar a volta para a versão antiga antes
de atualizar. Depois que o n8n 3.x altera o banco, trocar a tag da imagem para
2.x não devolve o banco ao estado anterior.

Testamos uma atualização da versão 2.49.9 para a versão estável 3.4.2, seguida
da restauração do backup original em volumes novos. O
[ensaio no GitHub Actions](https://github.com/motsell/n8n-compose-starter/actions/runs/46902403629)
terminou com sucesso em 2 minutos e 23 segundos. Usamos PostgreSQL 17, dados
sintéticos e um ambiente Linux x86-64 isolado.

## O que funcionou no teste

| Etapa | Versão | Login do proprietário | Credencial e webhook | Arquivo no volume do n8n |
| --- | --- | --- | --- | --- |
| Antes do backup | 2.49.9 | OK | OK | Preservado |
| Depois da atualização | 3.4.2 | OK | OK | Preservado |
| Após recriar o contêiner | 3.4.2 | OK | OK | Preservado |
| Restauração em volumes novos | 2.49.9 | OK | OK | Preservado |

Nas quatro etapas, o proprietário manteve o mesmo ID. A credencial criptografada
continuou autorizando o webhook sem precisar ser recriada. O webhook também
recusou as oito requisições com cabeçalho ausente ou incorreto. O arquivo de teste
no volume `.n8n` preservou seu conteúdo.

## Como preparar a sua atualização

1. Na versão 2.x (a partir da 2.39), abra **Settings → Migration Report** como
   proprietário ou administrador. Revise as duas abas, com os problemas
   da instância e dos workflows, antes de mudar de versão. Se ainda usa a
   instalação via npm ou npx, siga a orientação do n8n para migrar para Docker
   antes de passar para 3.x.
2. Guarde a imagem da versão original, o backup do PostgreSQL, o volume de aplicação,
   a configuração, a chave de criptografia e qualquer armazenamento externo.
   Trate as cópias como dados privados. Exportar workflows em JSON não recupera
   toda a instância.
3. Restaure tudo em outro ambiente com a versão original. Isole os webhooks e
   as automações de produção para que a cópia não envie mensagens, execute
   pagamentos ou processe trabalho duplicado.
4. Faça a atualização nessa cópia. Verifique o login, o funcionamento das
   credenciais e alguns workflows representativos. Repita as verificações
   após recriar o contêiner.
5. Teste a restauração da cópia anterior à atualização, de novo na versão 2.x,
   em volumes separados. Só avance para produção quando souber como recuperar
   os dados e quando tiver critérios de aprovação e de retorno definidos.

No ambiente de teste, paramos o n8n, criamos um dump do PostgreSQL em formato custom
e arquivamos o volume `.n8n` inteiro. A atualização usou os volumes originais.
Para voltar à versão anterior, restauramos o backup intacto em outro par de
volumes com a mesma chave de criptografia.

O ensaio verifica um workflow com autenticação por cabeçalho, uma conta e um
arquivo sintéticos. Caddy, DNS público, desempenho e os arquivos binários de
execuções antigas não fizeram parte desse teste. O
[ensaio de 28 de novembro](../evidence/major-upgrade-rehearsal-20261128.md)
verificou separadamente esses arquivos na versão 3.4.1 prerelease. Em outro teste, em 2 de dezembro, fizemos a [instalação nova e a restauração
com Caddy na versão 3.4.2](../evidence/n8n-full-starter-20261202.md).
Usamos uma rede interna e uma autoridade certificadora local. DNS público,
ACME e desempenho da VPS ficaram fora do teste.

## Se também precisar mudar de VPS

O MOTSELL aluga VPS Linux na Alemanha e na Finlândia; são servidores para
administrar por conta própria, não uma oferta de n8n gerenciado. O
[guia em português sobre a localização dos servidores e os pagamentos](https://motsell.com/pt-br/vps-pix)
inclui a opção de Pix listada pelo Digiseller. A disponibilidade dos métodos
e o valor final são confirmados na página de pagamento. Se seus usuários estão no Brasil, considere a latência até a
Europa antes de escolher o servidor.

## Referências para conferir antes de atualizar

- [Resultado completo do ensaio de restauração](../evidence/stable-upgrade-restore-20261202.md) (inglês e russo)
- [Código exato usado no teste](https://github.com/motsell/n8n-compose-starter/blob/d40084b9c431c8d83047d52ddd45f3e4880f257d/qa/stable_restore_smoke.py)
- [Orientações oficiais para o n8n 3.0](https://support.n8n.io/article/how-do-i-prepare-for-n-8-n-3-0)
- [Breaking changes da versão 3.x](https://docs.n8n.io/changelog/v30-breaking-changes)
