// Test and mock data: pt2-dpp-api/examples/dpp-example.vc.json as PT2's GET /dpp/{id} returns it.
import type { DppRecord } from '../../api/endpoints'

// Cast: PT2 adds its own JSON-LD context, which the generated tuple type for @context leaves out.
export const DEMO_DPP = {
  "dppId": "6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
  "productId": "https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
  "version": 1,
  "credential": "eyJhbGciOiJFUzI1NksiLCJ0eXAiOiJ2Yytqd3QifQ.eyJkZW1vIjp0cnVlfQ.c2lnbmF0dXJl",
  "credentialDigest": "9f2c4e1ab37d5c8e0f6a2b4c6d8e0f1a3b5c7d9e1f2a4b6c8d0e2f4a6b8c0d2e4f",
  "decoded": {
    "@context": [
      "https://www.w3.org/ns/credentials/v2",
      "https://vocabulary.uncefact.org/untp/0.8.0/context/",
      "https://api.ecochain.local/contexts/ecochain/0.2.0/context.jsonld"
    ],
    "type": [
      "DigitalProductPassport",
      "VerifiableCredential"
    ],
    "id": "https://api.ecochain.local/v1/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
    "name": "Digital Product Passport — Agua mineral 500 ml (unidad 6f1c2b8e)",
    "issuer": {
      "type": [
        "Party"
      ],
      "id": "did:web:api.ecochain.local:v1:entities:0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5",
      "name": "Fabricante Demo S.L."
    },
    "validFrom": "2026-10-13T10:00:00Z",
    "credentialSubject": {
      "type": [
        "Product"
      ],
      "id": "https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
      "name": "Agua mineral 500 ml",
      "idScheme": {
        "type": [
          "IdentifierScheme"
        ],
        "id": "https://id.ecochain.local/dpp",
        "name": "EcoChain item identifier"
      },
      "idGranularity": "item",
      "itemNumber": "6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
      "batchNumber": "L2026-10-A17",
      "productionDate": "2026-10-10",
      "productCategory": [
        {
          "type": [
            "Classification"
          ],
          "code": "2441",
          "name": "Aguas minerales y aguas gaseadas, sin azúcar ni aromatizar",
          "idScheme": {
            "type": [
              "IdentifierScheme"
            ],
            "id": "https://unstats.un.org/unsd/classifications/Econ/cpc",
            "name": "UN Central Product Classification (CPC) v2.1"
          }
        }
      ],
      "producedAtFacility": {
        "type": [
          "Facility"
        ],
        "id": "https://id.ecochain.local/facility/fabricante-demo-barcelona",
        "name": "Planta demo, Barcelona"
      },
      "countryOfProduction": {
        "countryCode": "ES",
        "countryName": "Spain"
      },
      "relatedParty": [
        {
          "role": "manufacturer",
          "party": {
            "type": [
              "Party"
            ],
            "id": "did:web:api.ecochain.local:v1:entities:0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5",
            "name": "Fabricante Demo S.L.",
            "registeredId": "B00000000",
            "idScheme": {
              "type": [
                "IdentifierScheme"
              ],
              "id": "https://sede.agenciatributaria.gob.es/nif",
              "name": "NIF (Agencia Tributaria)"
            },
            "registrationCountry": {
              "countryCode": "ES"
            }
          }
        }
      ],
      "packaging": {
        "description": "Botella PET transparente con tapón HDPE y etiqueta PP",
        "dimensions": {
          "weight": {
            "value": 18.5,
            "unit": "GRM"
          },
          "volume": {
            "value": 500,
            "unit": "MLT"
          }
        },
        "materialUsed": [
          {
            "name": "Cuerpo",
            "originCountry": {
              "countryCode": "ES"
            },
            "materialType": {
              "code": "PET",
              "name": "Polietileno tereftalato",
              "idScheme": {
                "id": "https://api.ecochain.local/voc/material",
                "name": "EcoChain material codes"
              }
            },
            "massFraction": 0.9,
            "recycledMassFraction": 0.25,
            "hazardous": false
          },
          {
            "name": "Tapón",
            "originCountry": {
              "countryCode": "ES"
            },
            "materialType": {
              "code": "HDPE",
              "name": "Polietileno de alta densidad",
              "idScheme": {
                "id": "https://api.ecochain.local/voc/material",
                "name": "EcoChain material codes"
              }
            },
            "massFraction": 0.08,
            "hazardous": false
          },
          {
            "name": "Etiqueta",
            "originCountry": {
              "countryCode": "ES"
            },
            "materialType": {
              "code": "PP",
              "name": "Polipropileno",
              "idScheme": {
                "id": "https://api.ecochain.local/voc/material",
                "name": "EcoChain material codes"
              }
            },
            "massFraction": 0.02,
            "hazardous": false
          }
        ]
      },
      "characteristics": {
        "packagingType": "PET_BOTTLE_CLEAR",
        "wasteStream": "YELLOW",
        "recyclable": true,
        "recyclingInstructions": "Vaciar y depositar con el tapón puesto."
      },
      "performanceClaim": [
        {
          "type": [
            "Claim"
          ],
          "id": "https://api.ecochain.local/v1/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12#claim-ghg",
          "name": "Huella de carbono del producto (cuna a puerta)",
          "claimDate": "2026-10-10",
          "referenceCriteria": [
            {
              "type": [
                "Criterion"
              ],
              "criteriaType": "published-standard",
              "id": "https://www.iso.org/standard/71206.html",
              "name": "ISO 14067:2018 Carbon footprint of products",
              "conformityTopic": [
                {
                  "type": [
                    "ConformityTopic"
                  ],
                  "id": "https://test.uncefact.org/vocabulary/conformity-topics/greenhouse-gas-emissions",
                  "name": "Greenhouse Gas Emissions"
                }
              ]
            }
          ],
          "claimedPerformance": [
            {
              "metric": {
                "type": [
                  "PerformanceMetric"
                ],
                "id": "https://api.ecochain.local/voc/metric/pcf-kgco2e",
                "name": "Product carbon footprint (kg CO2e por unidad)"
              },
              "measure": {
                "value": 0.082,
                "unit": "KGM"
              }
            }
          ]
        }
      ]
    }
  },
  "status": "SOLD",
  "anchorTxHash": null,
  "createdAt": "2026-10-13T10:00:00Z",
  "updatedAt": "2026-10-13T10:00:00Z"
} as unknown as DppRecord
