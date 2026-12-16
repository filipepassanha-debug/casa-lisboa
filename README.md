# Casas em Lisboa

Recolhe todos os dias anúncios de apartamentos à venda em Lisboa (T2 a T4, até ~420 mil €),
junta o mesmo imóvel anunciado em vários sites, guarda o histórico de preços e marca os anúncios retirados.
Avalia cada imóvel contra os critérios em `config.yaml` e gera uma página com lista e mapa (`site/index.html`).

## Fontes

| Fonte | Como | Estado |
|---|---|---|
| Imovirtual | dados JSON da própria página | ativo |
| Casa Sapo / SuperCasa | JSON-LD das páginas de resultados + ficha | ativo (8 s entre pedidos, o site limita a velocidade) |
| OLX | dados da página; só particulares | ativo |
| Idealista | API oficial gratuita (pedir acesso em developers.idealista.com) | desligado até haver credenciais |

## Critérios e pontuação

Tudo em `config.yaml`: orçamento, regra dos 10 minutos a pé do metro (com exceção para zonas a menos de 2 km do Marquês),
elevador a partir do 2.º andar, pesos da pontuação. Zonas a vigiar em `data/zonas.yaml` (proposta inicial, para rever).
Os minutos a pé são uma estimativa: distância em linha reta × 1,3 a 80 m/min.

## Correr à mão

```
pip install -r requirements.txt
python -m casas.run                  # recolha completa
python -m casas.run --so-pagina      # só refazer a página a partir da base de dados
python -m casas.run --fontes olx --max-detalhes 20
```

A recolha automática corre todos os dias em GitHub Actions (`.github/workflows/recolha.yml`) e guarda
`data/casas.sqlite` e `site/` no repositório. Favoritos, descartados e visitados ficam guardados no browser (localStorage).
