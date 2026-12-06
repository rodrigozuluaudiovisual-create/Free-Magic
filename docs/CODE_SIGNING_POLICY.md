# Política de assinatura de código

> Assinatura de código gratuita fornecida por [SignPath.io](https://about.signpath.io/), certificado da
> [SignPath Foundation](https://signpath.org/). *(Válido a partir da aprovação do projeto no programa.)*

## O que é assinado

Somente os instaladores oficiais do FREE MAGIC (`FREE MAGIC_<versão>_x64-setup.exe`), gerados pelo workflow
[CI](../.github/workflows/ci.yml) no GitHub Actions a partir de uma tag `v*` deste repositório. Nada compilado em
máquinas pessoais é assinado com o certificado da SignPath Foundation.

O instalador contém apenas código deste repositório (licença MIT) e o `uv` (MIT/Apache-2.0), com versão e SHA-256
fixados. Modelos de IA, Python e PyTorch **não** fazem parte do instalador: são baixados depois, no computador do
usuário, só com a confirmação dele.

## Papéis

| Papel | Quem |
|---|---|
| Autores (commit) | mantenedores do repositório |
| Revisores | mantenedores — toda alteração externa passa por pull request revisado |
| Aprovadores (cada assinatura) | mantenedor responsável pela release |

Contas de mantenedores no GitHub e no SignPath usam autenticação de dois fatores.

## Privacidade

O FREE MAGIC não envia dados a nenhum servidor do projeto. O servidor local escuta só em `127.0.0.1`. Conexões de
rede acontecem apenas para baixar o runtime e os modelos que o usuário autorizar, diretamente das fontes oficiais
(PyPI, python-build-standalone, GitHub, Hugging Face).
