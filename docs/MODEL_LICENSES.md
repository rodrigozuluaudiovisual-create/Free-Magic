# Licenças de motores e modelos

A licença do **código** e a licença dos **pesos** de um modelo são avaliadas separadamente.
Esta tabela é o levantamento inicial (Fase 1). **Cada linha deve ser reconfirmada na fonte oficial na fase de integração**
(licenças mudam entre versões) e o resultado gravado no registro de modelos com a data da verificação.

Legenda: ✅ permissiva · ⚠️ uso com restrições (aviso obrigatório) · ⛔ não comercial / incompatível como padrão.

## Bibliotecas e ferramentas

| Componente | Licença | Observação |
|---|---|---|
| PyTorch | BSD-3-Clause ✅ | |
| Hugging Face Diffusers | Apache-2.0 ✅ | |
| FastAPI / Uvicorn | MIT / BSD-3 ✅ | |
| Tauri 2 | MIT ou Apache-2.0 ✅ | |
| uv (Astral) | MIT ou Apache-2.0 ✅ | sidecar para provisionar o Python |
| FFmpeg | LGPL-2.1+ ✅ / GPL ⚠️ | distribuir build **LGPL** (sem `--enable-gpl`); builds "full" são GPL |
| ComfyUI | GPL-3.0 ⚠️ | integração opcional, instalada à parte e acessada via HTTP como processo separado |

## Modelos — candidatos por módulo

| Módulo | Modelo | Código | Pesos | Padrão? |
|---|---|---|---|---|
| Upscaler | Real-ESRGAN (x4plus, x2plus, anime) | BSD-3-Clause | BSD-3-Clause ✅ | sim |
| Upscaler | SwinIR | Apache-2.0 | Apache-2.0 ✅ | sim |
| Enhancer (rostos) | GFPGAN v1.4 | Apache-2.0 | verificar ⚠️ | candidato |
| Enhancer (rostos) | CodeFormer | S-Lab License 1.0 | não comercial ⛔ | apenas opcional |
| Generator | Stable Diffusion 1.5 | Apache-2.0 (Diffusers) | CreativeML OpenRAIL-M ⚠️ | candidato (baixo VRAM) |
| Generator | SDXL 1.0 | Apache-2.0 | CreativeML OpenRAIL++-M ⚠️ | candidato |
| Generator | FLUX.1 [schnell] | Apache-2.0 | Apache-2.0 ✅ | candidato (alto VRAM) |
| Generator | FLUX.1 [dev] | — | não comercial ⛔ | apenas opcional |
| Generator | Stable Diffusion 3.5 | — | Stability Community License ⚠️ | opcional |
| Relighting | IC-Light | Apache-2.0 | verificar ⚠️ | candidato |
| Editor (inpainting/remoção) | LaMa | Apache-2.0 | Apache-2.0 ✅ | candidato |
| Editor (máscaras) | Segment Anything 2 | Apache-2.0 | Apache-2.0 ✅ | candidato |
| Editor (fundo) | BiRefNet | MIT | MIT ✅ | candidato |
| Editor (fundo) | BRIA RMBG 1.4 / 2.0 | — | não comercial ⛔ | apenas opcional |
| Video (interpolação) | RIFE / Practical-RIFE | MIT | MIT ✅ | sim |
| Video (geração) | Wan 2.1 / 2.2 | Apache-2.0 | Apache-2.0 ✅ | candidato (CUDA) |
| Video (geração) | CogVideoX-2B | Apache-2.0 | Apache-2.0 ✅ | candidato |
| Video (geração) | LTX-Video | Apache-2.0 | licença própria ⚠️ | verificar |
| Video (geração) | HunyuanVideo | — | Tencent Community License (restrições territoriais) ⚠️ | opcional |

## Política

1. Modelos **padrão** devem ter pesos com licença permissiva (✅) ou OpenRAIL (⚠️, com aviso).
2. Modelos ⛔ nunca são baixados automaticamente; ficam em “Modelos opcionais” com a licença exibida e aceite explícito.
3. Modelos que exigem aceite no Hugging Face usam o token do próprio usuário, guardado no cofre do sistema.
4. Nenhum peso de modelo é versionado neste repositório (`models/` contém apenas o registro).

## Componentes adicionados na v0.4.0 (verificados em 2026-12-05)

| Componente | Licença | Uso |
|---|---|---|
| uv 0.13.13 (embutido no instalador) | MIT ou Apache-2.0 ✅ | provisiona Python e pacotes; licença copiada para `uv/LICENSE-MIT` |
| spandrel | MIT ✅ | carrega arquiteturas de super-resolução com unpickler restrito |
| torchvision | BSD-3-Clause ✅ | dependência do spandrel |
| psutil | BSD-3-Clause ✅ | RAM/CPU/rede |
| Real-ESRGAN x4plus, x2plus, general-x4v3, x4plus anime 6B | BSD-3-Clause ✅ (código e pesos, release oficial) | Upscaler padrão |

## Adicionados na v0.6.0 (verificados em 2026-12-05)

| Componente | Licença | Uso |
|---|---|---|
| diffusers | Apache-2.0 ✅ | pipeline SDXL |
| transformers · accelerate | Apache-2.0 ✅ | codificadores de texto · offload de VRAM |
| Stable Diffusion XL 1.0 base (rev 4621659) | CreativeML Open RAIL++-M ⚠️ | Generator; uso comercial permitido com restrições de uso — aviso exibido antes do download |

## Adicionados na v0.7.0 (verificados em 2026-12-05)

| Componente | Licença | Uso |
|---|---|---|
| BiRefNet — código e pesos (ZhengPeng7/BiRefNet, rev e2bf8e4) | MIT ✅ | remoção de fundo; uso comercial permitido |
| timm · kornia · einops | Apache-2.0 · Apache-2.0 · MIT ✅ | dependências do BiRefNet |

Descartado: RMBG-2.0 (BRIA) — pesos CC BY-NC 4.0, proíbem uso comercial.

## Adicionados na v0.8.0 (verificados em 2026-12-05)

| Componente | Licença | Uso |
|---|---|---|
| SDXL Inpainting 0.1 — UNet (diffusers/stable-diffusion-xl-1.0-inpainting-0.1, rev 115134f) | CreativeML Open RAIL++-M ⚠️ | inpainting/outpainting; uso comercial permitido com restrições de uso — aviso exibido antes do download |

## Adicionados na v0.9.0 (verificados em 2026-12-05)

| Componente | Licença | Uso |
|---|---|---|
| InstructPix2Pix (timbrooks/instruct-pix2pix, rev 31519b5, variante fp16) | MIT | edição por comandos de texto |
| Realistic Vision 5.1 (stablediffusionapi/realistic-vision-v51, rev 19e3643) | CreativeML Open RAIL-M ⚠️ | modelo base do relighting; uso comercial permitido com restrições de uso — aviso exibido antes do download |
| IC-Light FC (lllyasviel/ic-light, rev 9cad187) | código Apache-2.0 · pesos CreativeML Open RAIL-M ⚠️ | relighting; pesos somados aos do Realistic Vision 5.1 em memória |

## Adicionados na v0.10.0 (verificados em 2026-12-06)

| Componente | Licença | Uso |
|---|---|---|
| PyAV 19 (`av`, PyPI) | BSD-3-Clause | leitura/gravação de vídeo. A roda do PyPI traz as bibliotecas do FFmpeg (LGPL-3.0) compiladas com x264/x265 (GPL); ela é baixada do PyPI pelo runtime do usuário e **não é redistribuída** pelo instalador do FREE MAGIC |
| RIFE v4.26 — `RIFEv4.26_0921.zip` (hzwer/RIFE, rev 01fdc7e) | código e pesos MIT | interpolação de quadros; arquitetura IFNet adaptada em `backend/free_magic_backend/jobs/rife_arch.py` com atribuição |

## Adicionados na v0.11.0 (verificados em 2026-12-06)

| Componente | Licença | Uso |
|---|---|---|
| Wan 2.2 TI2V 5B (Wan-AI/Wan2.2-TI2V-5B-Diffusers, rev b8fff73) — transformer, UMT5-XXL, VAE | Apache-2.0 (código e pesos) | geração de vídeo a partir de texto ou imagem |

## Adicionados na v0.13.0 (verificados em 2026-12-06)

| Componente | Licença | Uso |
|---|---|---|
| Qwen-Image 2512 (Qwen/Qwen-Image-2512, rev 25468b9) — text encoder Qwen2.5-VL, VAE, tokenizer e configurações | Apache-2.0 (código e pesos) | geração texto → imagem e imagem → imagem |
| Transformer Qwen-Image 2512 em GGUF Q5_K_M (unsloth/Qwen-Image-2512-GGUF, rev 899597d) | Apache-2.0 (derivado do modelo oficial) | substitui o transformer BF16 (~41 GB) para caber em GPUs de 20 GB |
| Qwen-Image 2512 Lightning 8 passos (lightx2v/Qwen-Image-2512-Lightning, rev 4609161) | Apache-2.0 | LoRA do modo rápido |
| `gguf` (PyPI) | MIT | leitura de pesos GGUF pelo Diffusers |
| `peft` (PyPI) | Apache-2.0 | carregamento de LoRA pelo Diffusers |

**Não adotado:** Qwen-Image 2.1 (set/2026), sob a *Qwen Research License* (somente uso não comercial).
