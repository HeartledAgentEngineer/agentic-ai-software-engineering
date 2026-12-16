/**
 * KI-erstelltes, zweisprachiges AI-103-Starterpaket (aus Microsoft-Learn-Material, keine echten Prüfungsfragen).
 * Alle 5 offiziellen AI-103-Bereiche, alle 8 Aufgabenformen und Varianten je Kompetenz.
 * Schutzgrenze: Keine Originalprüfungsfragen, keine fremden Fragebanken; jede Aufgabe
 * basiert ausschließlich auf offiziellen Microsoft-Learn-Dokumentationen.
 */

const PRUEFSTAND_STANDARD = Object.freeze({
  status: "freigegeben",
  herkunft: "ki-erstellt",
  erstellerModell: "ExamTrainer-Redaktion",
  prueferModell: "Gegenpruefung-Schema-und-Fakten",
  prueferFamilie: "unabhaengige-redaktion",
  geprueftAm: "2026-12-07",
  befund: "KI-erstellt; fachlich gegen Microsoft Learn und Schema v1.0 geprüft."
});

export const AI103_STARTER_PACK = {
  schemaVersion: "1.0",
  paketId: "ai103-starter-2026-12",
  titel: "AI-103 Starterpaket (Alle 5 Bereiche & 8 Aufgabenformen)",
  pruefung: "AI-103",
  erstelltAm: "2026-12-07T13:30:00Z",
  fallstudien: [
    {
      id: "cs-nordwind-service",
      titel: {
        de: "Fallstudie: Nordwind Industrie-Service GmbH",
        en: "Case Study: Nordwind Industrial Service GmbH"
      },
      uebersicht: {
        de: "Nordwind betreibt ein Wartungsportal für Industriepumpen mit rund 12.000 mehrsprachigen Wartungshandbüchern (PDF) und monatlich 40.000 eingescannten Serviceberichten. Ein neues KI-Assistenzsystem soll Servicetechniker im Außendienst unterstützen und Belegdaten automatisiert in das ERP-System überführen.",
        en: "Nordwind operates a maintenance portal for industrial pumps with roughly 12,000 multilingual maintenance manuals (PDF) and 40,000 scanned service reports per month. A new AI assistant must support field technicians and transfer structured report data into the ERP system automatically."
      },
      umgebung: {
        de: "Bestehende Infrastruktur: Azure-Subscription mit Azure Entra ID, Azure Key Vault, Azure Blob Storage (privates VNet), Azure AI Foundry Projekt und einer zentralen Azure AI Services Ressource (S0). Web-Apps laufen als Azure App Service mit systemzugewiesener verwalteter Identität (Managed Identity). Lokale Werkstätten haben teilweise eingeschränkte Internetbandbreite.",
        en: "Existing infrastructure: Azure subscription with Microsoft Entra ID, Azure Key Vault, Azure Blob Storage (private VNet), an Azure AI Foundry project, and a central Azure AI Services resource (S0). Web apps run on Azure App Service with system-assigned managed identity. Regional workshops occasionally face limited internet bandwidth."
      },
      anforderungen: {
        de: "1) Keine statischen API-Schlüssel im Anwendungscode oder in App-Settings speichern.\n2) Techniker fragen auf Deutsch und Englisch nach exakten Ersatzteilnummern aus den PDF-Handbüchern; Antworten müssen mit Quellenverweis belegt sein.\n3) Eingescannte Serviceberichte enthalten Kundenname, Pumpen-Seriennummer und eine variable Positions-Tabelle, die strukturiert als JSON extrahiert werden soll.\n4) Personenbezogene Daten (Telefonnummern, E-Mail-Adressen) in Freitext-Kommentaren müssen vor der Archivierung unkenntlich gemacht werden.",
        en: "1) Never store static API keys in application code or app settings.\n2) Technicians ask in German and English for exact spare-part numbers from PDF manuals; answers must include source citations.\n3) Scanned service reports contain customer name, pump serial number, and a variable line-item table that must be extracted as structured JSON.\n4) Personal data (phone numbers, email addresses) in free-text comments must be redacted before archiving."
      }
    }
  ],
  fragen: [
    // =========================================================================
    // 1. GENAI & FOUNDRY AGENTS — MEHRFACHAUSWAHL (Variante A)
    // =========================================================================
    {
      id: "ai103-agents-0001",
      pruefung: "AI-103",
      bereich: "Implement generative AI and agentic solutions",
      teilziel: "Select tools for Microsoft Foundry agents",
      kompetenz: "foundry-agent-tools",
      schwierigkeit: "mittel",
      form: "mehrfach",
      auswahlAnzahl: 3,
      fehlermuster: ["halbe_treffer", "signalwort"],
      text: {
        de: "Ein Unternehmen erstellt in Microsoft Foundry einen Agenten für den technischen Innendienst. Der Agent soll Fragen aus internen PDF-Produkthandbüchern beantworten, aktuelle Wechselkurse aus dem öffentlichen Web einbeziehen und komplexe Rabattstaffeln deterministisch mit Python berechnen.",
        en: "A company builds an internal sales-support agent in Microsoft Foundry. The agent must answer questions from internal PDF product manuals, incorporate current exchange rates from the public web, and compute tiered discounts deterministically using Python."
      },
      frage: {
        de: "Welche drei Tools sollten Sie dem Foundry-Agenten hinzufügen? Wählen Sie drei Optionen.",
        en: "Which three tools should you attach to the Foundry agent? Select three options."
      },
      signalwoerter: {
        de: ["internen PDF-Produkthandbüchern", "öffentlichen Web", "mit Python berechnen"],
        en: ["internal PDF product manuals", "public web", "using Python"]
      },
      anforderungen: [
        {
          anforderung: { de: "Fragen aus eigenen PDF-Handbüchern beantworten", en: "Answer from internal PDF manuals" },
          loesung: { de: "A · File Search (mit Vector Store)", en: "A · File Search (with Vector Store)" }
        },
        {
          anforderung: { de: "Aktuelle Informationen aus dem öffentlichen Web", en: "Current public web information" },
          loesung: { de: "B · Grounding with Bing Search", en: "B · Grounding with Bing Search" }
        },
        {
          anforderung: { de: "Rabattstaffeln deterministisch mit Python berechnen", en: "Compute discounts deterministically in Python" },
          loesung: { de: "C · Code Interpreter", en: "C · Code Interpreter" }
        }
      ],
      optionen: [
        {
          key: "A",
          de: "File Search (mit Vector Store)",
          en: "File Search (with Vector Store)",
          richtig: true,
          erklaerung: {
            de: "Richtig: File Search indexiert hochgeladene PDF-Handbücher automatisch in einem Vector Store und liefert fundierte Antworten mit Quellenbezug.",
            en: "Correct: File Search indexes uploaded PDF manuals in a vector store and grounds answers with citations."
          }
        },
        {
          key: "B",
          de: "Grounding with Bing Search",
          en: "Grounding with Bing Search",
          richtig: true,
          erklaerung: {
            de: "Richtig: Grounding with Bing Search bindet tagesaktuelle Daten aus dem öffentlichen Web direkt in die Agentenantwort ein.",
            en: "Correct: Grounding with Bing Search brings up-to-date public web information into the agent's responses."
          }
        },
        {
          key: "C",
          de: "Code Interpreter",
          en: "Code Interpreter",
          richtig: true,
          erklaerung: {
            de: "Richtig: Code Interpreter führt Python-Code in einer isolierten Sandbox aus und verhindert Rechenfehler des Sprachmodells.",
            en: "Correct: Code Interpreter runs Python inside a sandboxed environment for accurate numerical calculations."
          }
        },
        {
          key: "D",
          de: "Azure Logic Apps Tool",
          en: "Azure Logic Apps tool",
          richtig: false,
          erklaerung: {
            de: "Köder: Logic Apps löst Workflows in externen Geschäftssystemen aus, ersetzt aber weder Dokumentensuche noch Python-Berechnungen.",
            en: "Distractor: Logic Apps triggers external business workflows rather than document retrieval or sandboxed Python execution."
          }
        },
        {
          key: "E",
          de: "Azure AI Translator",
          en: "Azure AI Translator",
          richtig: false,
          erklaerung: {
            de: "Köder: Translator übersetzt Texte zwischen Sprachen; im Szenario ist keine Sprachübersetzung gefordert.",
            en: "Distractor: Translator translates text across languages; translation is not requested here."
          }
        }
      ],
      trainerKernpunkte: [
        { de: "File Search für hochgeladene interne Dokumente (Vector Store)", en: "File Search for uploaded internal documents (Vector Store)" },
        { de: "Grounding with Bing Search für aktuelle Daten aus dem öffentlichen Web", en: "Grounding with Bing Search for live public web information" },
        { de: "Code Interpreter für verlässliche Python-Berechnungen in einer Sandbox", en: "Code Interpreter for deterministic sandboxed Python calculations" }
      ],
      merksatz: {
        de: "Eigene Dateien → File Search · Öffentliches Web → Bing Grounding · Rechnen/Diagramme → Code Interpreter.",
        en: "Own files → File Search · Public web → Bing Grounding · Math/charts → Code Interpreter."
      },
      quellen: [
        {
          titel: "Azure AI Foundry Agent Service — Tools overview",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/agents/concepts/tool-use",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 2. GENAI & FOUNDRY AGENTS — EINZELAUSWAHL (Variante B derselben Kompetenz!)
    // =========================================================================
    {
      id: "ai103-agents-0002",
      pruefung: "AI-103",
      bereich: "Implement generative AI and agentic solutions",
      teilziel: "Select tools for Microsoft Foundry agents",
      kompetenz: "foundry-agent-tools",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Ihr Foundry-Agent soll nach Freigabe durch einen Sachbearbeiter automatisch eine Bestell-E-Mail versenden und einen Datensatz in einem bestehenden SAP-Connector anlegen. Der Agent soll dazu keine eigenen HTTP-Clients programmieren.",
        en: "After clerk approval, your Foundry agent must automatically send an order confirmation email and create a record via an existing SAP connector without writing custom HTTP client code."
      },
      frage: {
        de: "Welche Tool-Integration im Foundry Agent Service passt am besten?",
        en: "Which Foundry Agent Service tool integration fits best?"
      },
      signalwoerter: {
        de: ["Bestell-E-Mail versenden", "bestehenden SAP-Connector", "keine eigenen HTTP-Clients"],
        en: ["send an order confirmation email", "existing SAP connector", "without writing custom HTTP client code"]
      },
      optionen: [
        {
          key: "A",
          de: "Azure Logic Apps als Agent-Tool anbinden",
          en: "Attach Azure Logic Apps as an agent tool",
          richtig: true,
          erklaerung: {
            de: "Richtig: Logic Apps bietet fertige Enterprise-Connectors (u. a. Office 365 Mail und SAP) und lässt sich direkt als Tool im Agent Service aufrufen.",
            en: "Correct: Logic Apps provides managed enterprise connectors (including mail and SAP) and integrates directly as an agent tool."
          }
        },
        {
          key: "B",
          de: "Code Interpreter aktivieren",
          en: "Enable Code Interpreter",
          richtig: false,
          erklaerung: {
            de: "Köder: Code Interpreter läuft in einer isolierten Sandbox ohne direkten Zugriff auf Enterprise-Connectors oder Mailserver.",
            en: "Distractor: Code Interpreter executes inside an isolated sandbox without enterprise connectors."
          }
        },
        {
          key: "C",
          de: "File Search mit Vector Store konfigurieren",
          en: "Configure File Search with Vector Store",
          richtig: false,
          erklaerung: {
            de: "Köder: File Search dient dem Lesen und Durchsuchen statischer Dateien, nicht dem Auslösen von Geschäftsprozessen.",
            en: "Distractor: File Search retrieves information from static files and cannot trigger business workflows."
          }
        },
        {
          key: "D",
          de: "Grounding with Bing Search hinzufügen",
          en: "Add Grounding with Bing Search",
          richtig: false,
          erklaerung: {
            de: "Köder: Bing Search liest öffentliche Webseiten und kann keine internen SAP-Transaktionen auslösen.",
            en: "Distractor: Bing Search only reads public web pages and cannot run internal SAP transactions."
          }
        }
      ],
      trainerKernpunkte: [
        { de: "Logic Apps liefert fertige Enterprise-Connectors ohne eigenen HTTP-Code", en: "Logic Apps provides managed enterprise connectors with no custom HTTP code" },
        { de: "Abgrenzung zu OpenAPI/Function Calling (wenn benutzerdefinierte APIs nötig sind)", en: "Contrast with OpenAPI/Function Calling when custom APIs are needed" }
      ],
      merksatz: {
        de: "Fertige Geschäftsabläufe & Enterprise-Connectors (Mail, SAP, Teams) → Azure Logic Apps Tool.",
        en: "Managed business workflows & enterprise connectors (Mail, SAP, Teams) → Azure Logic Apps tool."
      },
      quellen: [
        {
          titel: "Use Azure Logic Apps with Azure AI Foundry Agent Service",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/agents/how-to/tools/logic-apps",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 3. GENAI & AGENTS — JA/NEIN-RASTER (Evaluationsmetriken)
    // =========================================================================
    {
      id: "ai103-agents-0003",
      pruefung: "AI-103",
      bereich: "Implement generative AI and agentic solutions",
      teilziel: "Evaluate generative AI models and RAG quality",
      kompetenz: "foundry-evaluations",
      schwierigkeit: "mittel",
      form: "raster",
      fehlermuster: ["halbe_treffer", "architektur_grenzen"],
      text: {
        de: "Sie bewerten eine RAG-Anwendung in Azure AI Foundry mit den integrierten KI-gestützten Qualitäts-Evaluatoren. Bewerten Sie jede Aussage zur Bedeutung der Metriken.",
        en: "You evaluate a RAG application in Azure AI Foundry using the built-in AI-assisted quality evaluators. Evaluate each statement about the metrics."
      },
      frage: {
        de: "Wählen Sie für jede Aussage Ja oder Nein.",
        en: "Select Yes or No for each statement."
      },
      aussagen: [
        {
          id: "st1",
          de: "Groundedness misst, wie stark die generierte Antwort durch den bereitgestellten Kontext belegt ist und nicht halluziniert.",
          en: "Groundedness measures how well the generated response is supported by the provided context rather than hallucinated.",
          richtig: true,
          erklaerung: {
            de: "Ja: Groundedness prüft die Faktentreue der Antwort gegenüber dem mitgegebenen Abrufkontext (Retrieval Context).",
            en: "Yes: Groundedness checks whether claims in the answer align with the supplied retrieval context."
          }
        },
        {
          id: "st2",
          de: "Relevance bewertet ausschließlich die grammatikalische Flüssigkeit, unabhängig davon, ob die Nutzerfrage beantwortet wird.",
          en: "Relevance evaluates grammatical fluency only, regardless of whether the user question is answered.",
          richtig: false,
          erklaerung: {
            de: "Nein: Sprachliche Flüssigkeit misst Fluency. Relevance prüft hingegen, ob die Antwort direkt und vollständig auf die Nutzerfrage eingeht.",
            en: "No: Linguistic smoothness is measured by Fluency; Relevance assesses whether the answer directly addresses the user query."
          }
        },
        {
          id: "st3",
          de: "Mit Prompt Shields in Azure AI Content Safety lassen sich direkte und indirekte Prompt-Injection-Angriffe erkennen.",
          en: "Prompt Shields in Azure AI Content Safety detect both direct user prompt attacks and indirect document prompt injections.",
          richtig: true,
          erklaerung: {
            de: "Ja: Prompt Shields schützen sowohl vor direkten User-Prompt-Angriffen (Jailbreaks) als auch vor indirekten Anweisungen in externen Dokumenten.",
            en: "Yes: Prompt Shields protect against both direct user-prompt attacks and indirect instructions embedded in external documents."
          }
        }
      ],
      trainerKernpunkte: [
        { de: "Groundedness = Belegung durch den mitgelieferten Kontext (Anti-Halluzination)", en: "Groundedness = alignment with retrieved context" },
        { de: "Relevance vs. Fluency vs. Coherence sauber unterscheiden", en: "Distinguish Relevance vs. Fluency vs. Coherence" },
        { de: "Prompt Shields decken direkte (User) und indirekte (Dokument-)Injections ab", en: "Prompt Shields cover direct user and indirect document prompt injections" }
      ],
      merksatz: {
        de: "Groundedness = Kontexttreue · Relevance = Frage getroffen · Fluency = Sprachfluss · Prompt Shields = direkte & indirekte Injections.",
        en: "Groundedness = context fidelity · Relevance = answers the query · Fluency = grammar/flow · Prompt Shields = direct & indirect injections."
      },
      quellen: [
        {
          titel: "Observability and evaluation in Azure AI Foundry",
          url: "https://learn.microsoft.com/en-us/azure/ai-foundry/concepts/evaluation-metrics-built-in",
          abgerufenAm: "2026-12-07"
        },
        {
          titel: "Prompt Shields in Azure AI Content Safety",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/content-safety/concepts/jailbreak-detection",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 4–6. PLAN & MANAGE — JA/NEIN-SERIE (3 Fragen ohne Zurück!)
    // =========================================================================
    {
      id: "ai103-plan-0001",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Manage authentication and RBAC for Azure AI Services",
      kompetenz: "rbac-auth",
      schwierigkeit: "mittel",
      form: "serie",
      serieId: "serie-rbac-01",
      seriePosition: 1,
      serieGesamt: 3,
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Szenario (Serie 1/3): Eine produktive Azure App Service Web-App greift auf eine Azure OpenAI / Azure AI Services Ressource zu. Die Sicherheitsrichtlinie schreibt vor, dass statische API-Schlüssel vollständig deaktiviert werden (`disableLocalAuth = true`) und Zugriffe über Microsoft Entra ID autorisiert werden.\n\nVorgeschlagene Lösung: Sie aktivieren die systemzugewiesene Managed Identity auf der Web-App, weisen ihr auf der AI-Ressource die Rolle „Cognitive Services OpenAI User“ zu und nutzen im SDK `DefaultAzureCredential`.",
        en: "Scenario (Series 1/3): A production Azure App Service web app calls an Azure OpenAI / Azure AI Services resource. Security policy requires disabling static API keys (`disableLocalAuth = true`) and authorizing calls via Microsoft Entra ID.\n\nProposed solution: You enable a system-assigned Managed Identity on the web app, assign the 'Cognitive Services OpenAI User' role on the AI resource, and use `DefaultAzureCredential` in the SDK."
      },
      frage: {
        de: "Erfüllt diese Lösung das Ziel?",
        en: "Does this solution meet the goal?"
      },
      hinweis: {
        de: "Ja/Nein-Serie: Nach Bestätigung können Sie im Prüfungsmodus nicht zu dieser Frage zurückkehren.",
        en: "Yes/No series: Once confirmed in exam mode, you cannot return to this question."
      },
      signalwoerter: {
        de: ["disableLocalAuth = true", "Managed Identity", "Cognitive Services OpenAI User", "DefaultAzureCredential"],
        en: ["disableLocalAuth = true", "Managed Identity", "Cognitive Services OpenAI User", "DefaultAzureCredential"]
      },
      optionen: [
        {
          key: "JA",
          de: "Ja — die Lösung erfüllt das Ziel",
          en: "Yes — the solution meets the goal",
          richtig: true,
          erklaerung: {
            de: "Richtig: Managed Identity + Rolle „Cognitive Services OpenAI User“ + DefaultAzureCredential authentifiziert ohne API-Schlüssel direkt gegen Entra ID.",
            en: "Correct: Managed Identity + 'Cognitive Services OpenAI User' + DefaultAzureCredential authenticates via Entra ID with zero static keys."
          }
        },
        {
          key: "NEIN",
          de: "Nein — die Lösung erfüllt das Ziel nicht",
          en: "No — the solution does not meet the goal",
          richtig: false,
          erklaerung: {
            de: "Falsch: Diese Konfiguration ist genau der von Microsoft empfohlene schlüssellose Standardweg nach dem Prinzip der geringsten Rechte.",
            en: "Incorrect: This configuration is Microsoft's recommended keyless least-privilege pattern."
          }
        }
      ],
      trainerKernpunkte: [
        { de: "disableLocalAuth sperrt API-Keys vollständig", en: "disableLocalAuth disables static API keys completely" },
        { de: "Cognitive Services OpenAI User genügt für Inferenz-Aufrufe (kein Contributor nötig)", en: "Cognitive Services OpenAI User suffices for inference calls" }
      ],
      merksatz: {
        de: "Schlüssellos in Azure: Managed Identity + Cognitive Services OpenAI User + DefaultAzureCredential.",
        en: "Keyless in Azure: Managed Identity + Cognitive Services OpenAI User + DefaultAzureCredential."
      },
      quellen: [
        {
          titel: "Configure Azure OpenAI Service with Microsoft Entra ID authentication",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/openai/how-to/managed-identity",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },
    {
      id: "ai103-plan-0002",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Manage authentication and RBAC for Azure AI Services",
      kompetenz: "rbac-auth",
      schwierigkeit: "mittel",
      form: "serie",
      serieId: "serie-rbac-01",
      seriePosition: 2,
      serieGesamt: 3,
      fehlermuster: ["architektur_grenzen", "parameterwissen"],
      text: {
        de: "Szenario (Serie 2/3): Gleiche Sicherheitsrichtlinie: `disableLocalAuth = true` ist auf der Azure AI Services Ressource aktiv; Zugriffe müssen über Microsoft Entra ID autorisiert werden.\n\nVorgeschlagene Lösung: Sie speichern den primären API-Schlüssel der AI-Ressource in Azure Key Vault und lassen die Web-App das Geheimnis über eine Key-Vault-Referenz auslesen, um es im Header `api-key` mitzusenden.",
        en: "Scenario (Series 2/3): Same security policy: `disableLocalAuth = true` is enforced on the Azure AI Services resource; calls must be authorized via Microsoft Entra ID.\n\nProposed solution: You store the primary API key in Azure Key Vault and let the web app read it via a Key Vault reference to send in the `api-key` header."
      },
      frage: {
        de: "Erfüllt diese Lösung das Ziel?",
        en: "Does this solution meet the goal?"
      },
      hinweis: {
        de: "Ja/Nein-Serie: Nach Bestätigung können Sie im Prüfungsmodus nicht zu dieser Frage zurückkehren.",
        en: "Yes/No series: Once confirmed in exam mode, you cannot return to this question."
      },
      signalwoerter: {
        de: ["disableLocalAuth = true", "Header api-key"],
        en: ["disableLocalAuth = true", "api-key header"]
      },
      optionen: [
        {
          key: "JA",
          de: "Ja — die Lösung erfüllt das Ziel",
          en: "Yes — the solution meets the goal",
          richtig: false,
          erklaerung: {
            de: "Falsch: Sobald `disableLocalAuth = true` gesetzt ist, lehnt der Endpunkt jeden Aufruf mit `api-key` ab — egal, ob der Schlüssel aus Key Vault stammt.",
            en: "Incorrect: When `disableLocalAuth = true` is set, the endpoint rejects any `api-key` call, even if fetched from Key Vault."
          }
        },
        {
          key: "NEIN",
          de: "Nein — die Lösung erfüllt das Ziel nicht",
          en: "No — the solution does not meet the goal",
          richtig: true,
          erklaerung: {
            de: "Richtig: Key Vault schützt zwar Geheimnisse, aktiviert aber keine abgeschaltete lokale Schlüssel-Authentifizierung. Es wird ein Entra-ID-Token benötigt.",
            en: "Correct: Key Vault protects secrets but cannot override disabled local key auth. An Entra ID bearer token is required."
          }
        }
      ],
      merksatz: {
        de: "Ist disableLocalAuth aktiv, scheitert jeder api-key-Header — auch wenn der Key aus Key Vault kommt.",
        en: "When disableLocalAuth is enabled, any api-key header fails — even when retrieved from Key Vault."
      },
      quellen: [
        {
          titel: "Disable local authentication in Azure AI services",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/disable-local-auth",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },
    {
      id: "ai103-plan-0003",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Manage authentication and RBAC for Azure AI Services",
      kompetenz: "rbac-auth",
      schwierigkeit: "schwer",
      form: "serie",
      seriePosition: 3,
      serieId: "serie-rbac-01",
      serieGesamt: 3,
      fehlermuster: ["architektur_grenzen"],
      text: {
        de: "Szenario (Serie 3/3): Gleiche Sicherheitsrichtlinie: `disableLocalAuth = true` ist aktiv; die Web-App darf ausschließlich Inferenz-Anfragen senden und keine neuen Model-Deployments anlegen.\n\nVorgeschlagene Lösung: Sie weisen der Managed Identity der Web-App ausschließlich die Azure-Rolle „Reader“ auf der AI-Ressource zu und authentifizieren im SDK per `DefaultAzureCredential`.",
        en: "Scenario (Series 3/3): Same security policy: `disableLocalAuth = true` is active; the web app must run inference requests only and must not create model deployments.\n\nProposed solution: You assign only the Azure built-in 'Reader' role to the web app's Managed Identity on the AI resource and authenticate with `DefaultAzureCredential`."
      },
      frage: {
        de: "Erfüllt diese Lösung das Ziel?",
        en: "Does this solution meet the goal?"
      },
      hinweis: {
        de: "Letzte Frage dieser Ja/Nein-Serie.",
        en: "Final question of this Yes/No series."
      },
      signalwoerter: {
        de: ["Reader", "Inferenz-Anfragen"],
        en: ["Reader", "inference requests"]
      },
      optionen: [
        {
          key: "JA",
          de: "Ja — die Lösung erfüllt das Ziel",
          en: "Yes — the solution meets the goal",
          richtig: false,
          erklaerung: {
            de: "Falsch: Die allgemeine Rolle „Reader“ gewährt nur Lesezugriff auf die Control Plane, aber keine Datenebenen-Rechte (`dataActions`) für Inferenzaufrufe.",
            en: "Incorrect: Built-in 'Reader' grants control-plane read only and lacks data-plane permissions (`dataActions`) required for inference."
          }
        },
        {
          key: "NEIN",
          de: "Nein — die Lösung erfüllt das Ziel nicht",
          en: "No — the solution does not meet the goal",
          richtig: true,
          erklaerung: {
            de: "Richtig: Für Inferenz-Datenebenen-Aufrufe ist eine spezialisierte Datenebenen-Rolle wie „Cognitive Services OpenAI User“ (oder „Cognitive Services User“) nötig.",
            en: "Correct: Data-plane inference calls require a role with dataActions such as 'Cognitive Services OpenAI User' or 'Cognitive Services User'."
          }
        }
      ],
      merksatz: {
        de: "Reader = nur Control Plane lesen · Für Inferenz (Data Plane) braucht es Cognitive Services (OpenAI) User.",
        en: "Reader = control-plane read only · Data-plane inference requires Cognitive Services (OpenAI) User."
      },
      quellen: [
        {
          titel: "Role-based access control for Azure OpenAI Service",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/openai/how-to/role-based-access-control",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 7. PLAN & MANAGE — DROPDOWN & CODE-LÜCKE (Docker Container)
    // =========================================================================
    {
      id: "ai103-plan-0004",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Deploy Azure AI Services containers",
      kompetenz: "ai-containers",
      schwierigkeit: "mittel",
      form: "dropdown",
      fehlermuster: ["parameterwissen", "reihenfolge_syntax"],
      text: {
        de: "Sie möchten den Azure AI Language Sentiment-Container lokal auf Port 8080 des Host-Rechners bereitstellen (Container-Port 5000). Die Abrechnung erfolgt gegen Ihren bestehenden Azure-Endpunkt; die Lizenzbedingungen müssen akzeptiert werden.",
        en: "You want to run the Azure AI Language sentiment container locally on host port 8080 (container port 5000), billed against your existing Azure endpoint, accepting the license terms."
      },
      frage: {
        de: "Vervollständigen Sie den Docker-Startbefehl über die drei Dropdown-Lücken.",
        en: "Complete the Docker run command using the three dropdown gaps."
      },
      codeVorlage:
        "docker run --rm -it -p {{0}} --memory 8g --cpus 2 \\\n  mcr.microsoft.com/azure-cognitive-services/textanalytics/sentiment:latest \\\n  {{1}}=accept \\\n  {{2}}=https://my-ai-res.cognitiveservices.azure.com/ \\\n  ApiKey=<KEY>",
      luecken: [
        {
          id: "gap-port",
          label: { de: "Port-Zuordnung (Host:Container)", en: "Port mapping (Host:Container)" },
          optionen: ["5000:8080", "8080:5000", "8080:8080", "443:5000"],
          richtig: "8080:5000",
          erklaerung: {
            de: "Docker `-p` erwartet immer `HostPort:ContainerPort`. Da der Dienst auf Host 8080 erreichbar sein soll und im Container auf 5000 lauscht, ist `8080:5000` korrekt.",
            en: "Docker `-p` uses `HostPort:ContainerPort`. Exposing container port 5000 on host port 8080 requires `8080:5000`."
          }
        },
        {
          id: "gap-eula",
          label: { de: "Lizenzparameter", en: "License parameter" },
          optionen: ["License", "Eula", "AcceptTerms", "Agreement"],
          richtig: "Eula",
          erklaerung: {
            de: "Azure-AI-Container erwarten zwingend das Argument `Eula=accept`, sonst bricht der Start sofort ab.",
            en: "Azure AI containers strictly require `Eula=accept` to start."
          }
        },
        {
          id: "gap-billing",
          label: { de: "Abrechnungs-Endpunkt-Parameter", en: "Billing endpoint parameter" },
          optionen: ["Endpoint", "Billing", "MeteringUrl", "ResourceUri"],
          richtig: "Billing",
          erklaerung: {
            de: "Der Endpunkt zur Nutzungszählung heißt in Azure-AI-Containern exakt `Billing=<Endpoint-URI>` (nicht `Endpoint`).",
            en: "The usage-metering endpoint argument for Azure AI containers is specifically `Billing=<Endpoint-URI>`."
          }
        }
      ],
      trainerKernpunkte: [
        { de: "Port-Mapping immer Host:Container (8080:5000)", en: "Port mapping is always Host:Container (8080:5000)" },
        { de: "Pflichtargumente für Connected Containers: Eula=accept, Billing=<URI>, ApiKey=<Key>", en: "Required connected-container args: Eula=accept, Billing=<URI>, ApiKey=<Key>" }
      ],
      merksatz: {
        de: "Azure-AI-Container = -p Host:Container + Eula=accept + Billing=<URI> + ApiKey=<Key>.",
        en: "Azure AI Container = -p Host:Container + Eula=accept + Billing=<URI> + ApiKey=<Key>."
      },
      quellen: [
        {
          titel: "Install and run containers for Azure AI services",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/containers/container-faq",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 8. PLAN & MANAGE — EINZELAUSWAHL (Monitoring / Diagnostic Settings)
    // =========================================================================
    {
      id: "ai103-plan-0005",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Monitor Azure AI Services and configure diagnostics",
      kompetenz: "monitoring-diagnostics",
      schwierigkeit: "leicht",
      form: "einzel",
      fehlermuster: ["signalwort", "parameterwissen"],
      text: {
        de: "Ihr Betriebsteam muss Fehlercodes (HTTP 429/500) und Aufruflatenzen einer Azure AI Services Ressource langfristig in einem Log Analytics Workspace per KQL auswerten und bei Überschreiten einer Fehlerquote automatisch benachrichtigt werden.",
        en: "Your operations team must query HTTP 429/500 error codes and call latencies of an Azure AI Services resource over time using KQL in a Log Analytics workspace and trigger alerts when error rates spike."
      },
      frage: {
        de: "Welche Funktion konfigurieren Sie direkt auf der Azure AI Services Ressource?",
        en: "Which feature do you configure directly on the Azure AI Services resource?"
      },
      signalwoerter: {
        de: ["Log Analytics Workspace", "KQL auswerten", "automatisch benachrichtigt"],
        en: ["Log Analytics workspace", "using KQL", "trigger alerts"]
      },
      optionen: [
        {
          key: "A",
          de: "Diagnostic Settings (Diagnoseeinstellungen) mit Ziel Log Analytics Workspace + Azure Monitor Alert Rule",
          en: "Diagnostic Settings targeting a Log Analytics workspace + Azure Monitor alert rule",
          richtig: true,
          erklaerung: {
            de: "Richtig: Diagnostic Settings leiten `Audit`-, `RequestResponse`-Logs und `AllMetrics` in Log Analytics weiter, wo KQL-Abfragen und Alert Rules greifen.",
            en: "Correct: Diagnostic Settings stream `Audit`, `RequestResponse`, and `AllMetrics` into Log Analytics for KQL queries and alert rules."
          }
        },
        {
          key: "B",
          de: "Azure Advisor Empfehlungen aktivieren",
          en: "Enable Azure Advisor recommendations",
          richtig: false,
          erklaerung: {
            de: "Köder: Azure Advisor gibt Optimierungstipps zu Kosten/Sicherheit, sammelt aber keine Request-Logs für KQL.",
            en: "Distractor: Azure Advisor provides cost/security recommendations, not per-request KQL log ingestion."
          }
        },
        {
          key: "C",
          de: "Azure Policy Zuweisung mit Effekt Audit",
          en: "Azure Policy assignment with Audit effect",
          richtig: false,
          erklaerung: {
            de: "Köder: Azure Policy prüft Ressourcenkonfigurationen (Governance), protokolliert aber keine HTTP-429-Laufzeitfehler.",
            en: "Distractor: Azure Policy evaluates resource compliance, not runtime HTTP 429 telemetry."
          }
        },
        {
          key: "D",
          de: "Resource Locks (CanNotDelete) setzen",
          en: "Apply Resource Locks (CanNotDelete)",
          richtig: false,
          erklaerung: {
            de: "Köder: Locks verhindern versehentliches Löschen, bieten aber kein Monitoring.",
            en: "Distractor: Resource locks prevent accidental deletion and provide no monitoring."
          }
        }
      ],
      merksatz: {
        de: "KQL-Abfragen auf AI-Logs (Audit, RequestResponse) → Diagnostic Settings an Log Analytics Workspace.",
        en: "KQL queries on AI logs (Audit, RequestResponse) → Diagnostic Settings to a Log Analytics workspace."
      },
      quellen: [
        {
          titel: "Monitor Azure AI services",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/diagnostic-logging",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 9. COMPUTER VISION — ZUORDNUNG (Dienste -> Anforderungen)
    // =========================================================================
    {
      id: "ai103-vision-0001",
      pruefung: "AI-103",
      bereich: "Implement computer vision solutions",
      teilziel: "Select Azure AI Vision, Custom Vision, and Face capabilities",
      kompetenz: "vision-service-selection",
      schwierigkeit: "mittel",
      form: "zuordnung",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Ordnen Sie jede konkrete Bildverarbeitungs-Anforderung dem passenden Azure-Vision-Dienst bzw. Feature zu.",
        en: "Match each concrete computer vision requirement to the most appropriate Azure Vision service or feature."
      },
      frage: {
        de: "Ordnen Sie jedem Ziel genau einen Dienst zu.",
        en: "Assign exactly one service to each target requirement."
      },
      zuordnungQuellen: [
        { id: "src-read", de: "Azure AI Vision — Image Analysis 4.0 (Read OCR)", en: "Azure AI Vision — Image Analysis 4.0 (Read OCR)" },
        { id: "src-custom-od", de: "Azure AI Custom Vision (Object Detection)", en: "Azure AI Custom Vision (Object Detection)" },
        { id: "src-face", de: "Azure AI Face (Liveness & Verification)", en: "Azure AI Face (Liveness & Verification)" },
        { id: "src-caption", de: "Azure AI Vision — Image Analysis 4.0 (Dense Captions)", en: "Azure AI Vision — Image Analysis 4.0 (Dense Captions)" }
      ],
      zuordnungZiele: [
        {
          id: "tgt-1",
          de: "Eigene Firmendefekte (Risse auf Leiterplatten) mit Bounding Boxes auf Fotos lokalisieren",
          en: "Locate proprietary circuit-board cracks with bounding boxes on photos",
          richtigQuelleId: "src-custom-od",
          erklaerung: {
            de: "Benutzerdefinierte Objekte inkl. Position (Bounding Box) erfordern Custom Vision im Modus Object Detection.",
            en: "Custom domain objects with bounding-box locations require Custom Vision Object Detection."
          }
        },
        {
          id: "tgt-2",
          de: "Gedruckten und handgeschriebenen Text aus Fotos von Straßenschildern ohne eigenes Training auslesen",
          en: "Extract printed and handwritten text from street-sign photos without custom training",
          richtigQuelleId: "src-read",
          erklaerung: {
            de: "Allgemeines OCR für Fotos/Schilder ohne Training übernimmt Azure AI Vision Image Analysis 4.0 (Feature Read).",
            en: "General OCR on photos and signs without custom training is handled by Azure AI Vision Read."
          }
        },
        {
          id: "tgt-3",
          de: "Automatisch kurze Bildbeschreibungen für mehrere Bildregionen zur Barrierefreiheit erzeugen",
          en: "Automatically generate short text descriptions for multiple image regions for accessibility",
          richtigQuelleId: "src-caption",
          erklaerung: {
            de: "Dense Captions liefert natürlichsprachliche Beschreibungen für bis zu zehn erkannte Bildbereiche.",
            en: "Dense Captions generates natural-language descriptions for up to ten detected image regions."
          }
        },
        {
          id: "tgt-4",
          de: "Prüfen, ob beim Selfie-Onboarding eine reale Person statt eines ausgedruckten Fotos vor der Kamera steht",
          en: "Verify during selfie onboarding that a live person—not a printed photo—is in front of the camera",
          richtigQuelleId: "src-face",
          erklaerung: {
            de: "Spoofing-Schutz bei Identitätsprüfungen ist der Kernzweck von Azure AI Face Liveness (Limited Access beachten).",
            en: "Anti-spoofing during identity onboarding is the purpose of Azure AI Face Liveness (subject to Limited Access)."
          }
        }
      ],
      merksatz: {
        de: "Eigene Klassen + Position → Custom Vision Object Detection · Standard-OCR → Vision Read · Bildregionen beschreiben → Dense Captions · Echtzeit-Person → Face Liveness.",
        en: "Custom classes + boxes → Custom Vision Object Detection · General OCR → Vision Read · Region descriptions → Dense Captions · Anti-spoof → Face Liveness."
      },
      quellen: [
        {
          titel: "What is Azure AI Vision Image Analysis?",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/overview-image-analysis",
          abgerufenAm: "2026-12-07"
        },
        {
          titel: "What is Custom Vision?",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/custom-vision-service/overview",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 10. COMPUTER VISION — EINZELAUSWAHL (Custom Vision Edge Export / Compact)
    // =========================================================================
    {
      id: "ai103-vision-0002",
      pruefung: "AI-103",
      bereich: "Implement computer vision solutions",
      teilziel: "Train and export Custom Vision models for edge deployment",
      kompetenz: "custom-vision-export",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["signalwort", "parameterwissen"],
      text: {
        de: "Ein Produktionswerk möchte ein selbst trainiertes Custom-Vision-Bildklassifikationsmodell direkt offline als ONNX-Datei auf einem Industrie-PC am Fließband ausführen. Beim Versuch, das Modell zu exportieren, fehlt die Schaltfläche „Export“.",
        en: "A manufacturing plant wants to run a custom-trained Custom Vision image classification model offline as an ONNX file on an industrial PC on the assembly line. When attempting to export, the Export button is unavailable."
      },
      frage: {
        de: "Was ist die Ursache und wie beheben Sie das Problem?",
        en: "What is the cause and how do you resolve it?"
      },
      signalwoerter: {
        de: ["offline als ONNX-Datei", "Schaltfläche Export fehlt"],
        en: ["offline as an ONNX file", "Export button is unavailable"]
      },
      optionen: [
        {
          key: "A",
          de: "Das Projekt nutzt eine Standard-Domäne; wechseln Sie in den Projekteinstellungen auf eine „Compact“-Domäne (z. B. General [compact]) und trainieren Sie erneut.",
          en: "The project uses a standard domain; switch to a 'Compact' domain (e.g., General [compact]) in project settings and retrain.",
          richtig: true,
          erklaerung: {
            de: "Richtig: Nur Compact-Domänen sind auf Edge-/Offline-Größe optimiert und lassen sich als ONNX, TensorFlow, CoreML oder Dockerfile exportieren.",
            en: "Correct: Only Compact domains are exportable to ONNX, TensorFlow, CoreML, or Docker containers."
          }
        },
        {
          key: "B",
          de: "Wechseln Sie die Trainingsressource vom Tarif F0 auf S0, ohne das Modell neu zu trainieren.",
          en: "Upgrade the training resource from F0 to S0 without retraining.",
          richtig: false,
          erklaerung: {
            de: "Köder: Der Preis-Tarif schaltet den Export bei Standard-Domänen nicht frei — entscheidend ist die Compact-Domäne.",
            en: "Distractor: Changing pricing tier does not enable export on non-compact domains."
          }
        },
        {
          key: "C",
          de: "Fügen Sie mindestens 1.000 weitere Trainingsbilder pro Tag hinzu.",
          en: "Add at least 1,000 more training images per tag.",
          richtig: false,
          erklaerung: {
            de: "Köder: Die Bildanzahl beeinflusst die Modellgüte, schaltet aber keinen Export bei Nicht-Compact-Domänen frei.",
            en: "Distractor: Image count improves quality but does not unlock export for standard domains."
          }
        },
        {
          key: "D",
          de: "Aktivieren Sie Smart Cropping in Azure AI Vision.",
          en: "Enable Smart Cropping in Azure AI Vision.",
          richtig: false,
          erklaerung: {
            de: "Köder: Smart Cropping erzeugt Vorschaubilder und hat nichts mit dem Export von Custom-Vision-Modellen zu tun.",
            en: "Distractor: Smart Cropping generates thumbnails and is unrelated to Custom Vision export."
          }
        }
      ],
      merksatz: {
        de: "Custom Vision offline/Edge exportieren (ONNX, TensorFlow, Docker) → zwingend eine „Compact“-Domäne wählen!",
        en: "Export Custom Vision to edge/offline (ONNX, TensorFlow, Docker) → must use a 'Compact' domain!"
      },
      quellen: [
        {
          titel: "Export your model for use with mobile devices or edge (Custom Vision)",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/custom-vision-service/export-your-model",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 11. TEXT ANALYSIS (LANGUAGE & SPEECH) — EINZELAUSWAHL (Orchestration)
    // =========================================================================
    {
      id: "ai103-lang-0001",
      pruefung: "AI-103",
      bereich: "Implement text analysis solutions",
      teilziel: "Combine CLU and Custom Question Answering with Orchestration Workflow",
      kompetenz: "language-orchestration",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Ein Kundenportal verfügt bereits über ein Conversational Language Understanding (CLU)-Projekt für Auftragsaktionen (z. B. ‚Lieferung verschieben‘) und zwei Custom-Question-Answering-Wissensdatenbanken für Garantie- und Versand-FAQs. Alle Nutzeranfragen sollen über einen einzigen zentralen Endpunkt an das passende Teilprojekt weitergeleitet werden.",
        en: "A customer portal already has a Conversational Language Understanding (CLU) project for order actions (e.g., 'reschedule delivery') and two Custom Question Answering knowledge bases for warranty and shipping FAQs. All user utterances must be routed through a single unified endpoint to the right sub-project."
      },
      frage: {
        de: "Welche Funktion von Azure AI Language setzen Sie dafür ein?",
        en: "Which Azure AI Language feature should you use?"
      },
      signalwoerter: {
        de: ["CLU-Projekt", "Custom-Question-Answering", "einzigen zentralen Endpunkt", "weitergeleitet"],
        en: ["CLU project", "Custom Question Answering", "single unified endpoint", "routed"]
      },
      optionen: [
        {
          key: "A",
          de: "Orchestration Workflow in Language Studio",
          en: "Orchestration Workflow in Language Studio",
          richtig: true,
          erklaerung: {
            de: "Richtig: Orchestration Workflow verbindet mehrere CLU- und Custom-Question-Answering-Projekte hinter einem einzigen Vorhersage-Endpunkt.",
            en: "Correct: Orchestration Workflow connects multiple CLU and Custom Question Answering projects behind one prediction endpoint."
          }
        },
        {
          key: "B",
          de: "Custom Named Entity Recognition (Custom NER)",
          en: "Custom Named Entity Recognition (Custom NER)",
          richtig: false,
          erklaerung: {
            de: "Köder: Custom NER extrahiert domänenspezifische Entitäten aus unstrukturiertem Text, übernimmt aber kein Routing zwischen Projekten.",
            en: "Distractor: Custom NER extracts domain-specific entities from text; it does not route between CLU and QnA projects."
          }
        },
        {
          key: "C",
          de: "Custom Text Classification (Single Label)",
          en: "Custom Text Classification (Single Label)",
          richtig: false,
          erklaerung: {
            de: "Köder: Text Classification ordnet Dokumente Kategorien zu, ruft aber keine verknüpften CLU-/QnA-Projekte direkt auf.",
            en: "Distractor: Text Classification assigns document labels but does not orchestrate CLU and QnA deployments."
          }
        },
        {
          key: "D",
          de: "Key Phrase Extraction",
          en: "Key Phrase Extraction",
          richtig: false,
          erklaerung: {
            de: "Köder: Key Phrase Extraction liefert nur Hauptbegriffe aus Texten ohne Absichtserkennung oder Projekt-Routing.",
            en: "Distractor: Key Phrase Extraction only lists main talking points without intent routing."
          }
        }
      ],
      merksatz: {
        de: "CLU + Custom Question Answering hinter EINEM Endpunkt verbinden → Orchestration Workflow.",
        en: "Combine CLU + Custom Question Answering behind ONE endpoint → Orchestration Workflow."
      },
      quellen: [
        {
          titel: "What is orchestration workflow in Azure AI Language?",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/language-service/orchestration-workflow/overview",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 12. TEXT ANALYSIS — REIHENFOLGE (Speech SDK Echtzeit-Übersetzung)
    // =========================================================================
    {
      id: "ai103-lang-0002",
      pruefung: "AI-103",
      bereich: "Implement text analysis solutions",
      teilziel: "Implement speech-to-speech translation using Azure AI Speech SDK",
      kompetenz: "speech-translation-flow",
      schwierigkeit: "mittel",
      form: "reihenfolge",
      fehlermuster: ["reihenfolge_syntax", "parameterwissen"],
      text: {
        de: "Sie entwickeln eine Anwendung mit dem Azure AI Speech SDK, die gesprochene deutsche Eingaben vom Mikrofon in englischen Text übersetzt. Bringen Sie die vier SDK-Schritte in die fachlich korrekte Reihenfolge.",
        en: "You build an app with the Azure AI Speech SDK that translates spoken German microphone input into English text. Put the four SDK steps into the correct logical sequence."
      },
      frage: {
        de: "Ordnen Sie die vier Schritte von oben (Schritt 1) nach unten (Schritt 4).",
        en: "Order the four steps from top (Step 1) to bottom (Step 4)."
      },
      schritte: [
        {
          id: "sp-1",
          de: "SpeechTranslationConfig mit Schlüssel/Token und Region erzeugen",
          en: "Create SpeechTranslationConfig with key/token and region",
          erklaerung: {
            de: "Schritt 1: Ohne SpeechTranslationConfig fehlen Authentifizierung, Region und Sprachoptionen.",
            en: "Step 1: SpeechTranslationConfig initializes credentials, region, and translation settings."
          }
        },
        {
          id: "sp-2",
          de: "Quellsprache (`speech_recognition_language = 'de-DE'`) und Zielsprache (`add_target_language('en')`) festlegen",
          en: "Set source language (`speech_recognition_language = 'de-DE'`) and target language (`add_target_language('en')`)",
          erklaerung: {
            de: "Schritt 2: Quell- und Zielsprache müssen vor dem Instanziieren des Recognizers auf der Konfiguration gesetzt sein.",
            en: "Step 2: Source and target languages must be configured before instantiating the recognizer."
          }
        },
        {
          id: "sp-3",
          de: "AudioConfig (Mikrofon) erstellen und TranslationRecognizer mit beiden Konfigurationen instanziieren",
          en: "Create AudioConfig (microphone) and instantiate TranslationRecognizer with both configs",
          erklaerung: {
            de: "Schritt 3: Der TranslationRecognizer verbindet Sprach-/Übersetzungskonfiguration mit der Audioquelle.",
            en: "Step 3: TranslationRecognizer binds the translation config and audio input."
          }
        },
        {
          id: "sp-4",
          de: "`recognize_once_async()` aufrufen und `result.translations['en']` auswerten",
          en: "Call `recognize_once_async()` and read `result.translations['en']`",
          erklaerung: {
            de: "Schritt 4: Erst nach dem Aufruf liefert das Ergebnis-Objekt das Übersetzungs-Dictionary je Zielsprache.",
            en: "Step 4: Invoking recognition returns the result object containing the `translations` map."
          }
        }
      ],
      merksatz: {
        de: "Speech SDK Reihenfolge: Config erstellen → Sprachen setzen → AudioConfig + Recognizer bauen → recognize_once aufrufen.",
        en: "Speech SDK order: Create config → set languages → build AudioConfig + Recognizer → call recognize_once."
      },
      quellen: [
        {
          titel: "Quickstart: Translate speech with Azure AI Speech SDK",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-speech-translation",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 13. TEXT ANALYSIS — DROPDOWN (REST / SDK PII Redaction)
    // =========================================================================
    {
      id: "ai103-lang-0003",
      pruefung: "AI-103",
      bereich: "Implement text analysis solutions",
      teilziel: "Detect and redact PII using Azure AI Language",
      kompetenz: "language-pii-sdk",
      schwierigkeit: "mittel",
      form: "dropdown",
      fehlermuster: ["parameterwissen", "reihenfolge_syntax"],
      text: {
        de: "Vervollständigen Sie den Python-Code (SDK `azure-ai-textanalytics`), um personenbezogene Daten (PII) mit Entra-ID-Authentifizierung zu erkennen und den geschwärzten Text auszugeben.",
        en: "Complete the Python code (`azure-ai-textanalytics` SDK) to detect PII with Entra ID authentication and print the redacted text."
      },
      frage: {
        de: "Wählen Sie für jede der drei Code-Lücken den korrekten Ausdruck.",
        en: "Select the correct expression for each of the three code gaps."
      },
      codeVorlage:
        "from azure.identity import DefaultAzureCredential\nfrom azure.ai.textanalytics import {{0}}\n\nclient = {{0}}(endpoint=ENDPOINT, credential=DefaultAzureCredential())\nresponse = client.{{1}}(documents, language='de')\nfor doc in response:\n    print(doc.{{2}})",
      luecken: [
        {
          id: "pii-client",
          label: { de: "SDK-Clientklasse", en: "SDK client class" },
          optionen: ["TextAnalyticsClient", "LanguageStudioClient", "OpenAIClient", "DocumentIntelligenceClient"],
          richtig: "TextAnalyticsClient",
          erklaerung: {
            de: "Das Python-Paket `azure-ai-textanalytics` stellt für PII, Sentiment und Entities die Klasse `TextAnalyticsClient` bereit.",
            en: "`azure-ai-textanalytics` exposes `TextAnalyticsClient` for PII, sentiment, and entity recognition."
          }
        },
        {
          id: "pii-method",
          label: { de: "Methode für PII-Erkennung", en: "Method for PII detection" },
          optionen: ["recognize_entities", "recognize_pii_entities", "extract_key_phrases", "analyze_sentiment"],
          richtig: "recognize_pii_entities",
          erklaerung: {
            de: "Nur `recognize_pii_entities` klassifiziert personenbezogene Daten und liefert automatisch das geschwärzte Feld `redacted_text`.",
            en: "Only `recognize_pii_entities` detects personal data and returns the `redacted_text` property."
          }
        },
        {
          id: "pii-prop",
          label: { de: "Eigenschaft mit geschwärztem Text", en: "Property holding redacted text" },
          optionen: ["masked_body", "redacted_text", "clean_document", "anonymized_output"],
          richtig: "redacted_text",
          erklaerung: {
            de: "Das Ergebnisdokument enthält die geschwärzte Version (mit Sternchen) exakt unter `doc.redacted_text`.",
            en: "The response document exposes the asterisk-masked output on `doc.redacted_text`."
          }
        }
      ],
      merksatz: {
        de: "PII in Python: TextAnalyticsClient → recognize_pii_entities() → doc.redacted_text.",
        en: "PII in Python: TextAnalyticsClient → recognize_pii_entities() → doc.redacted_text."
      },
      quellen: [
        {
          titel: "How to detect Personally Identifiable Information (PII)",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/language-service/personally-identifiable-information/how-to-call",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 14. INFORMATION EXTRACTION — MEHRFACHAUSWAHL (Azure AI Search Hybrid + Semantic)
    // =========================================================================
    {
      id: "ai103-info-0001",
      pruefung: "AI-103",
      bereich: "Implement information extraction solutions",
      teilziel: "Optimize retrieval quality in Azure AI Search",
      kompetenz: "rag-hybrid-search",
      schwierigkeit: "mittel",
      form: "mehrfach",
      auswahlAnzahl: 2,
      fehlermuster: ["halbe_treffer", "signalwort"],
      text: {
        de: "Ihr RAG-Suchindex in Azure AI Search liefert bei reiner Vektorsuche ungenaue Treffer, sobald Nutzer nach exakten Bauteilnummern (z. B. ‚PMP-4092-X‘) suchen. Gleichzeitig sollen konzeptionell beschriebene Störungen nach inhaltlicher Relevanz ganz oben einsortiert werden.",
        en: "Your RAG index in Azure AI Search misses exact part numbers (e.g., 'PMP-4092-X') under pure vector search, while conceptually phrased fault descriptions still need top semantic relevance ranking."
      },
      frage: {
        de: "Welche zwei Funktionen kombinieren Sie in Azure AI Search für die beste Trefferqualität? Wählen Sie zwei Optionen.",
        en: "Which two Azure AI Search capabilities should you combine for the highest retrieval quality? Select two options."
      },
      signalwoerter: {
        de: ["exakten Bauteilnummern", "konzeptionell beschriebene Störungen", "inhaltlicher Relevanz ganz oben"],
        en: ["exact part numbers", "conceptually phrased", "semantic relevance ranking"]
      },
      anforderungen: [
        {
          anforderung: { de: "Exakte Bauteilnummern + konzeptionelle Ähnlichkeit parallel finden", en: "Match exact part codes AND conceptual similarity" },
          loesung: { de: "A · Hybrid Search (BM25-Volltext + Vektorsuche mit RRF)", en: "A · Hybrid Search (BM25 keyword + vector with RRF)" }
        },
        {
          anforderung: { de: "Top-Kandidaten nach tiefer inhaltlicher Relevanz neu sortieren", en: "Re-rank top candidates by semantic relevance" },
          loesung: { de: "B · Semantic Ranker aktivieren", en: "B · Enable Semantic Ranker" }
        }
      ],
      optionen: [
        {
          key: "A",
          de: "Hybrid Search (Kombination aus Volltext-BM25 und Vektorsuche per Reciprocal Rank Fusion)",
          en: "Hybrid Search (combining BM25 keyword search and vector search via Reciprocal Rank Fusion)",
          richtig: true,
          erklaerung: {
            de: "Richtig: BM25 trifft exakte Kennungen wie ‚PMP-4092-X‘, während Vektoren semantische Ähnlichkeit erfassen; RRF führt beide Ergebnislisten zusammen.",
            en: "Correct: BM25 matches exact identifiers like 'PMP-4092-X' while vectors capture meaning; RRF fuses both ranked lists."
          }
        },
        {
          key: "B",
          de: "Semantic Ranker auf die fusionierten Top-Ergebnisse anwenden",
          en: "Apply Semantic Ranker on top of the fused results",
          richtig: true,
          erklaerung: {
            de: "Richtig: Der Semantic Ranker (L2-Reranking) bewertet die Top-50-Kandidaten mit Sprachverständnis neu und hebt die relevantesten Passagen nach oben.",
            en: "Correct: Semantic Ranker performs L2 deep-learning reranking on the top 50 candidates for superior precision."
          }
        },
        {
          key: "C",
          de: "Volltext-Indexfelder auf `searchable: false` setzen",
          en: "Set full-text fields to `searchable: false`",
          richtig: false,
          erklaerung: {
            de: "Köder: `searchable: false` schaltet die lexikalische Volltextsuche ab und verschlechtert gerade die Suche nach exakten Teilenummern.",
            en: "Distractor: Setting `searchable: false` disables lexical keyword matching for part numbers."
          }
        },
        {
          key: "D",
          de: "Nur Suggesters (Autocomplete) statt Suchabfragen nutzen",
          en: "Use Suggesters (autocomplete) instead of search queries",
          richtig: false,
          erklaerung: {
            de: "Köder: Suggesters liefern Tippvorschläge, ersetzen aber kein Hybrid-/Semantic-Retrieval für RAG.",
            en: "Distractor: Suggesters provide typeahead completions and do not replace hybrid/semantic RAG retrieval."
          }
        }
      ],
      merksatz: {
        de: "Beste RAG-Trefferqualität in Azure AI Search = Hybrid Search (Keyword + Vektor/RRF) + Semantic Ranker.",
        en: "Best RAG retrieval quality in Azure AI Search = Hybrid Search (keyword + vector/RRF) + Semantic Ranker."
      },
      quellen: [
        {
          titel: "Hybrid search in Azure AI Search",
          url: "https://learn.microsoft.com/en-us/azure/search/hybrid-search-overview",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 15. INFORMATION EXTRACTION — EINZELAUSWAHL (Variante B rag-hybrid-search: Indexer/Skillset)
    // =========================================================================
    {
      id: "ai103-info-0002",
      pruefung: "AI-103",
      bereich: "Implement information extraction solutions",
      teilziel: "Configure Azure AI Search indexers, skillsets, and incremental enrichment",
      kompetenz: "rag-hybrid-search",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["parameterwissen", "signalwort"],
      text: {
        de: "Eine Azure AI Search Enrichment Pipeline verarbeitet täglich 50.000 PDFs mit OCR- und Entity-Skills. Wenn Sie nur einen neuen Custom Skill am Ende des Skillsets hinzufügen, sollen die teuren OCR-Ergebnisse unveränderter Dokumente nicht erneut berechnet werden.",
        en: "An Azure AI Search enrichment pipeline processes 50,000 PDFs daily with OCR and entity skills. When you append one new custom skill to the skillset, you want to avoid re-running expensive OCR on unchanged documents."
      },
      frage: {
        de: "Welche Einstellung aktivieren Sie für den Indexer?",
        en: "Which setting should you enable on the indexer?"
      },
      signalwoerter: {
        de: ["unveränderter Dokumente nicht erneut berechnet", "teuren OCR-Ergebnisse"],
        en: ["avoid re-running expensive OCR on unchanged documents"]
      },
      optionen: [
        {
          key: "A",
          de: "Incremental Enrichment (Enrichment Cache in Azure Blob Storage)",
          en: "Incremental enrichment (enrichment cache in Azure Blob Storage)",
          richtig: true,
          erklaerung: {
            de: "Richtig: Der Enrichment Cache speichert Zwischenergebnisse der Skills in Blob Storage, sodass bei Änderungen am Skillset nur betroffene Schritte neu laufen.",
            en: "Correct: Incremental enrichment caches skill outputs in Azure Blob Storage so unchanged steps are reused when the skillset evolves."
          }
        },
        {
          key: "B",
          de: "Knowledge Store Projections aktivieren",
          en: "Enable Knowledge Store projections",
          richtig: false,
          erklaerung: {
            de: "Köder: Der Knowledge Store exportiert angereicherte Daten für BI/Analysen, dient aber nicht als Wiederverwendungs-Cache für Indexer-Läufe.",
            en: "Distractor: Knowledge Store projects enriched outputs for downstream analytics; it does not cache skill execution for indexer reruns."
          }
        },
        {
          key: "C",
          de: "Batch Size auf 1 setzen",
          en: "Set batch size to 1",
          richtig: false,
          erklaerung: {
            de: "Köder: Eine kleine Batch Size verlangsamt die Verarbeitung und verhindert keine erneute OCR-Ausführung.",
            en: "Distractor: Reducing batch size slows indexing and does not prevent OCR recomputation."
          }
        },
        {
          key: "D",
          de: "Index-Replicas von 1 auf 3 erhöhen",
          en: "Increase index replicas from 1 to 3",
          richtig: false,
          erklaerung: {
            de: "Köder: Replicas skalieren Abfragelast und Hochverfügbarkeit, nicht das Zwischenspeichern von Skillset-Ausgaben.",
            en: "Distractor: Replicas scale query throughput and availability, not skillset caching."
          }
        }
      ],
      merksatz: {
        de: "Teure Skills bei unveränderten Dokumenten wiederverwenden → Incremental Enrichment (Cache) · Daten für Power BI ausleiten → Knowledge Store.",
        en: "Reuse expensive skill outputs across reruns → Incremental Enrichment (cache) · Export for analytics → Knowledge Store."
      },
      quellen: [
        {
          titel: "Incremental enrichment and caching in Azure AI Search",
          url: "https://learn.microsoft.com/en-us/azure/search/cognitive-search-incremental-indexing-conceptual",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 16. INFORMATION EXTRACTION — EINZELAUSWAHL (Document Intelligence Custom Models)
    // =========================================================================
    {
      id: "ai103-info-0003",
      pruefung: "AI-103",
      bereich: "Implement information extraction solutions",
      teilziel: "Select Document Intelligence prebuilt and custom models",
      kompetenz: "doc-intelligence-models",
      schwierigkeit: "mittel",
      form: "einzel",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Ein Logistikunternehmen erhält Frachtpapiere von 40 verschiedenen Speditionen. Die Dokumente enthalten dieselben Zielfelder (Absender, Frachtnummer, Gewicht), besitzen aber stark abweichende, teils mehrseitige Layouts.",
        en: "A logistics company receives bills of lading from 40 different carriers. The documents share the same target fields (shipper, waybill number, weight) but vary widely in multi-page layouts."
      },
      frage: {
        de: "Welcher Custom-Modelltyp in Azure AI Document Intelligence ist dafür vorgesehen?",
        en: "Which custom model type in Azure AI Document Intelligence is designed for this scenario?"
      },
      signalwoerter: {
        de: ["40 verschiedenen Speditionen", "stark abweichende, teils mehrseitige Layouts"],
        en: ["40 different carriers", "vary widely in multi-page layouts"]
      },
      optionen: [
        {
          key: "A",
          de: "Custom Neural Model (Benutzerdefiniertes neuronales Modell)",
          en: "Custom neural model",
          richtig: true,
          erklaerung: {
            de: "Richtig: Custom Neural Models nutzen Deep Learning und kommen mit variablen, halbstrukturierten und unstrukturierten Layouts zuverlässig zurecht.",
            en: "Correct: Custom neural models use deep learning to handle varied, semi-structured, and unstructured layouts."
          }
        },
        {
          key: "B",
          de: "Custom Template Model",
          en: "Custom template model",
          richtig: false,
          erklaerung: {
            de: "Köder: Template Models eignen sich für starre, visuell identische Formulare mit festen Feldpositionen — nicht für 40 stark unterschiedliche Layouts.",
            en: "Distractor: Template models assume consistent fixed visual layouts rather than 40 distinct carrier formats."
          }
        },
        {
          key: "C",
          de: "Prebuilt Read Model",
          en: "Prebuilt Read model",
          richtig: false,
          erklaerung: {
            de: "Köder: Das Read-Modell extrahiert nur Rohtext/Zeilen, aber keine benannten fachlichen Zielfelder.",
            en: "Distractor: Prebuilt Read extracts raw text lines without domain-specific named field extraction."
          }
        },
        {
          key: "D",
          de: "Prebuilt Business Card Model",
          en: "Prebuilt Business Card model",
          richtig: false,
          erklaerung: {
            de: "Köder: Das Visitenkarten-Modell ist auf Kontaktkarten spezialisiert und kennt keine Frachtfelder.",
            en: "Distractor: The business card model targets contact cards, not shipping waybills."
          }
        }
      ],
      merksatz: {
        de: "Starre Formulare mit fester Position → Custom Template · Stark wechselnde Layouts → Custom Neural.",
        en: "Fixed-position forms → Custom Template · Widely varying layouts → Custom Neural."
      },
      quellen: [
        {
          titel: "Custom extraction models in Azure AI Document Intelligence",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/custom-models",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 17. INFORMATION EXTRACTION — EINZELAUSWAHL (Content Understanding — Variante B)
    // =========================================================================
    {
      id: "ai103-info-0004",
      pruefung: "AI-103",
      bereich: "Implement information extraction solutions",
      teilziel: "Extract multimodal structured data with Azure AI Content Understanding",
      kompetenz: "doc-intelligence-models",
      schwierigkeit: "schwer",
      form: "einzel",
      fehlermuster: ["signalwort"],
      text: {
        de: "Ein Versicherer muss Schadensmeldungen verarbeiten, die aus PDF-Formularen, Schadensfotos und aufgezeichneten Kundentelefonaten (Audio) bestehen, und alle Quellen in ein einheitliches benutzerdefiniertes JSON-Schema überführen.",
        en: "An insurer must process claims consisting of PDF forms, damage photos, and recorded customer phone calls (audio), transforming all modalities into one unified custom JSON schema."
      },
      frage: {
        de: "Welcher Azure-AI-Dienst vereint diese multimodale Extraktion in konfigurierbaren Analyzern?",
        en: "Which Azure AI service unifies this multimodal extraction using configurable analyzers?"
      },
      signalwoerter: {
        de: ["PDF-Formularen, Schadensfotos und aufgezeichneten Kundentelefonaten", "einheitliches benutzerdefiniertes JSON-Schema"],
        en: ["PDF forms, damage photos, and recorded customer phone calls", "unified custom JSON schema"]
      },
      optionen: [
        {
          key: "A",
          de: "Azure AI Content Understanding (in Microsoft Foundry)",
          en: "Azure AI Content Understanding (in Microsoft Foundry)",
          richtig: true,
          erklaerung: {
            de: "Richtig: Azure AI Content Understanding extrahiert strukturierte Felder nach einem eigenen Schema aus Dokumenten, Bildern, Audio und Video in einer einheitlichen Pipeline.",
            en: "Correct: Azure AI Content Understanding extracts custom-schema fields across documents, images, audio, and video via unified analyzers."
          }
        },
        {
          key: "B",
          de: "Azure AI Translator (Document Translation)",
          en: "Azure AI Translator (Document Translation)",
          richtig: false,
          erklaerung: {
            de: "Köder: Document Translation übersetzt Dateien unter Beibehaltung des Layouts, extrahiert aber keine multimodalen JSON-Schemas.",
            en: "Distractor: Document Translation translates files while preserving layout; it does not extract multimodal JSON schemas."
          }
        },
        {
          key: "C",
          de: "Azure AI Personalizer",
          en: "Azure AI Personalizer",
          richtig: false,
          erklaerung: {
            de: "Köder: Personalizer wählt Inhalte per Reinforcement Learning aus und dient nicht der multimodalen Informationsextraktion.",
            en: "Distractor: Personalizer ranks UI actions via reinforcement learning and does not extract multimodal fields."
          }
        },
        {
          key: "D",
          de: "Azure AI Immersive Reader",
          en: "Azure AI Immersive Reader",
          richtig: false,
          erklaerung: {
            de: "Köder: Immersive Reader unterstützt das Leseverständnis in Lern-Apps, nicht die Datenextraktion.",
            en: "Distractor: Immersive Reader is a reading-accessibility tool, not an extraction service."
          }
        }
      ],
      merksatz: {
        de: "Dokument + Bild + Audio + Video → ein gemeinsames JSON-Schema = Azure AI Content Understanding.",
        en: "Document + image + audio + video → one unified JSON schema = Azure AI Content Understanding."
      },
      quellen: [
        {
          titel: "What is Azure AI Content Understanding?",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/content-understanding/overview",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 18. GENAI & AGENTS — REIHENFOLGE (CI/CD & Evaluation Pipeline)
    // =========================================================================
    {
      id: "ai103-plan-0006",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Implement CI/CD and automated evaluation for generative AI apps (GenAIOps)",
      kompetenz: "genaiops-cicd",
      schwierigkeit: "mittel",
      form: "reihenfolge",
      fehlermuster: ["reihenfolge_syntax"],
      text: {
        de: "Sie richten eine automatisierte GenAIOps-Pipeline (GitHub Actions / Azure DevOps) für eine Prompt-Änderung in Microsoft Foundry ein, damit fehlerhafte Prompts nie unbemerkt in Produktion gehen.",
        en: "You configure an automated GenAIOps pipeline (GitHub Actions / Azure DevOps) for prompt changes in Microsoft Foundry so degraded prompts never reach production unchecked."
      },
      frage: {
        de: "Bringen Sie die vier Schritte der CI/CD-Freigabekette in die richtige Reihenfolge.",
        en: "Arrange the four CI/CD release-gate steps in the correct sequence."
      },
      schritte: [
        {
          id: "ci-1",
          de: "Prompt-Vorlage und Konfigurationsänderungen per Pull Request im Git-Repository einreichen",
          en: "Submit prompt template and configuration changes via a Pull Request in Git",
          erklaerung: {
            de: "Schritt 1: Versionierung in Git ist der Auslöser jeder reproduzierbaren CI/CD-Pipeline.",
            en: "Step 1: Git versioning and a Pull Request trigger the automated CI/CD workflow."
          }
        },
        {
          id: "ci-2",
          de: "Batch-Evaluation gegen einen kuratierten Testdatensatz ausführen (Groundedness, Relevance, Safety)",
          en: "Run batch evaluation against a curated test dataset (Groundedness, Relevance, Safety)",
          erklaerung: {
            de: "Schritt 2: Vor jedem Deployment misst die Evaluation Qualität und Sicherheit gegen definierte Schwellenwerte.",
            en: "Step 2: Automated evaluation scores quality and safety against baseline thresholds prior to deployment."
          }
        },
        {
          id: "ci-3",
          de: "Schwellenwert-Gate prüfen und nur bei grünem Ergebnis in die Produktionsumgebung ausrollen",
          en: "Enforce threshold gates and deploy to production only when checks pass",
          erklaerung: {
            de: "Schritt 3: Ein automatisches Qualitäts-Gate blockiert Regressionen vor dem Produktiv-Rollout.",
            en: "Step 3: The automated quality gate blocks regressions before production rollout."
          }
        },
        {
          id: "ci-4",
          de: "Kontinuierliches Monitoring und Tracing (Application Insights / OpenTelemetry) im Betrieb überwachen",
          en: "Monitor live telemetry and traces continuously (Application Insights / OpenTelemetry)",
          erklaerung: {
            de: "Schritt 4: Im laufenden Betrieb erkennen Traces und Qualitätsmetriken Drift und neue Fehlermuster.",
            en: "Step 4: Production tracing and continuous evaluation detect drift and regressions after release."
          }
        }
      ],
      merksatz: {
        de: "GenAIOps-Takt: Git-PR → Batch-Evaluation → Qualitäts-Gate & Deploy → Live-Tracing & Monitoring.",
        en: "GenAIOps flow: Git PR → Batch evaluation → Quality gate & deploy → Live tracing & monitoring."
      },
      quellen: [
        {
          titel: "Integrate evaluations into CI/CD pipelines in Azure AI Foundry",
          url: "https://learn.microsoft.com/en-us/azure/ai-foundry/how-to/develop/evaluate-sdk",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 19–21. FALLSTUDIE NORDWIND (3 verknüpfte Aufgaben!)
    // =========================================================================
    {
      id: "ai103-case-0001",
      pruefung: "AI-103",
      bereich: "Plan and manage an Azure AI solution",
      teilziel: "Design secure authentication in an enterprise AI architecture",
      kompetenz: "case-nordwind-security",
      schwierigkeit: "mittel",
      form: "fallstudie",
      fallstudieId: "cs-nordwind-service",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Beziehen Sie sich auf die Fallstudie „Nordwind Industrie-Service GmbH“ (Reiter: Bestehende Umgebung & Anforderungen Nr. 1). Die Web-App im App Service ruft die zentrale Azure AI Services Ressource auf.",
        en: "Refer to the 'Nordwind Industrial Service GmbH' case study (tabs: Existing Environment & Requirement #1). The App Service web app calls the central Azure AI Services resource."
      },
      frage: {
        de: "Wie erfüllen Sie Anforderung 1 (keine statischen API-Schlüssel im Code oder in App-Settings) mit minimalem Betriebsaufwand?",
        en: "How do you satisfy Requirement 1 (no static API keys in code or app settings) with minimal operational overhead?"
      },
      signalwoerter: {
        de: ["systemzugewiesener verwalteter Identität", "Keine statischen API-Schlüssel"],
        en: ["system-assigned managed identity", "Never store static API keys"]
      },
      optionen: [
        {
          key: "A",
          de: "Die bestehende systemzugewiesene Managed Identity des App Service per Azure RBAC auf der AI-Services-Ressource berechtigen und lokale Schlüssel-Authentifizierung deaktivieren",
          en: "Grant the existing App Service system-assigned managed identity Azure RBAC access on the AI Services resource and disable local key auth",
          richtig: true,
          erklaerung: {
            de: "Richtig: Die Managed Identity ist bereits vorhanden; zusammen mit RBAC und `disableLocalAuth` entfallen sämtliche statischen Schlüssel und deren Rotation.",
            en: "Correct: The managed identity already exists; combining RBAC with disabled local auth eliminates all static keys and key rotation."
          }
        },
        {
          key: "B",
          de: "Den API-Schlüssel als Klartext in einer `.env`-Datei in das Git-Repository committen",
          en: "Commit the API key in plain text inside a `.env` file in Git",
          richtig: false,
          erklaerung: {
            de: "Köder: Verstößt massiv gegen Anforderung 1 und grundlegende Sicherheitsregeln.",
            en: "Distractor: Violates Requirement 1 and fundamental security practices."
          }
        },
        {
          key: "C",
          de: "Für jeden Servicetechniker einen eigenen statischen Subscription-Key ausstellen",
          en: "Issue a separate static subscription key per field technician",
          richtig: false,
          erklaerung: {
            de: "Köder: Azure AI Services hat nur zwei statische Schlüssel pro Ressource und Anforderung 1 verbietet statische API-Schlüssel.",
            en: "Distractor: Azure AI Services only provides two static keys per resource and Requirement 1 forbids static keys."
          }
        },
        {
          key: "D",
          de: "Einen anonymen öffentlichen Endpunkt ohne Authentifizierung konfigurieren",
          en: "Configure an anonymous unauthenticated public endpoint",
          richtig: false,
          erklaerung: {
            de: "Köder: Azure AI Services unterstützt keinen ungeschützten anonymen Zugriff.",
            en: "Distractor: Azure AI Services does not support unauthenticated anonymous calls."
          }
        }
      ],
      merksatz: {
        de: "Ist Managed Identity im Fallstudien-Reiter ‚Umgebung‘ bereits erwähnt, ist RBAC + Managed Identity fast immer der Zielweg.",
        en: "When Managed Identity is mentioned in the case study's Environment tab, RBAC + Managed Identity is almost always the intended solution."
      },
      quellen: [
        {
          titel: "Authenticate requests to Azure AI services",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/authentication",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },
    {
      id: "ai103-case-0002",
      pruefung: "AI-103",
      bereich: "Implement information extraction solutions",
      teilziel: "Extract structured tables and fields from scanned service reports",
      kompetenz: "case-nordwind-extraction",
      schwierigkeit: "mittel",
      form: "fallstudie",
      fallstudieId: "cs-nordwind-service",
      fehlermuster: ["signalwort"],
      text: {
        de: "Beziehen Sie sich auf die Fallstudie „Nordwind Industrie-Service GmbH“ (Anforderung 3). Die 40.000 eingescannten Serviceberichte enthalten Kopfdaten (Kundenname, Pumpen-Seriennummer) sowie eine variable Positions-Tabelle für das ERP-System.",
        en: "Refer to 'Nordwind Industrial Service GmbH' (Requirement 3). The 40,000 scanned service reports contain header fields (customer name, pump serial number) and a variable line-item table for the ERP system."
      },
      frage: {
        de: "Welchen Dienst und Ansatz wählen Sie für die strukturierte Extraktion der Serviceberichte?",
        en: "Which service and approach should you choose for structured extraction of the service reports?"
      },
      signalwoerter: {
        de: ["Kundenname, Pumpen-Seriennummer", "variable Positions-Tabelle", "strukturiert als JSON"],
        en: ["customer name, pump serial number", "variable line-item table", "structured JSON"]
      },
      optionen: [
        {
          key: "A",
          de: "Azure AI Document Intelligence mit einem trainierten Custom-Modell (inkl. dynamischer Tabellen- und Felddefinition)",
          en: "Azure AI Document Intelligence with a trained custom model (including dynamic table and field schema)",
          richtig: true,
          erklaerung: {
            de: "Richtig: Document Intelligence Custom Models extrahieren sowohl firmenspezifische Kopfdaten (Pumpen-Seriennummer) als auch variable mehrzeilige Tabellen sauber als JSON.",
            en: "Correct: Document Intelligence custom models extract custom header fields and variable multi-row tables directly as structured JSON."
          }
        },
        {
          key: "B",
          de: "Azure AI Vision Image Tagging",
          en: "Azure AI Vision image tagging",
          richtig: false,
          erklaerung: {
            de: "Köder: Image Tagging liefert allgemeine Schlagwörter zum Bildinhalt, aber keine ERP-Tabellen oder Seriennummern.",
            en: "Distractor: Image Tagging produces generic keywords rather than structured ERP tables and fields."
          }
        },
        {
          key: "C",
          de: "Azure AI Speech Batch Transcription",
          en: "Azure AI Speech Batch Transcription",
          richtig: false,
          erklaerung: {
            de: "Köder: Speech Batch verarbeitet Audiodateien, keine eingescannten PDF-Serviceberichte.",
            en: "Distractor: Speech Batch processes audio recordings, not scanned PDF reports."
          }
        },
        {
          key: "D",
          de: "Azure AI Content Safety Text Moderation",
          en: "Azure AI Content Safety text moderation",
          richtig: false,
          erklaerung: {
            de: "Köder: Content Safety erkennt schädliche Inhalte, extrahiert aber keine Tabellen aus Scans.",
            en: "Distractor: Content Safety filters harmful content and does not extract structured tables."
          }
        }
      ],
      merksatz: {
        de: "Firmenspezifische Scans mit Kopfdaten + variablen Positionstabellen → Document Intelligence Custom Model.",
        en: "Company-specific scanned forms with header fields + variable tables → Document Intelligence Custom Model."
      },
      quellen: [
        {
          titel: "Document Intelligence custom models and dynamic tables",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/train/custom-model",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },
    {
      id: "ai103-case-0003",
      pruefung: "AI-103",
      bereich: "Implement text analysis solutions",
      teilziel: "Combine RAG grounding and PII redaction in an enterprise solution",
      kompetenz: "case-nordwind-rag-pii",
      schwierigkeit: "mittel",
      form: "fallstudie",
      fallstudieId: "cs-nordwind-service",
      auswahlAnzahl: 2,
      fehlermuster: ["halbe_treffer", "signalwort"],
      text: {
        de: "Beziehen Sie sich auf die Fallstudie „Nordwind Industrie-Service GmbH“ (Anforderungen 2 und 4). Techniker benötigen quellenbelegte Antworten zu Ersatzteilnummern aus den PDF-Handbüchern, und Freitext-Kommentare müssen vor der Archivierung von Telefonnummern und E-Mail-Adressen bereinigt werden.",
        en: "Refer to 'Nordwind Industrial Service GmbH' (Requirements 2 and 4). Technicians need citation-backed answers for spare-part numbers from PDF manuals, and free-text comments must be scrubbed of phone numbers and email addresses before archiving."
      },
      frage: {
        de: "Welche zwei Dienste decken Anforderung 2 und Anforderung 4 gezielt ab? Wählen Sie zwei Optionen.",
        en: "Which two services directly satisfy Requirement 2 and Requirement 4? Select two options."
      },
      anforderungen: [
        {
          anforderung: { de: "Anforderung 2: Exakte Ersatzteilnummern aus 12.000 PDFs mit Quellenbeleg", en: "Req 2: Exact part numbers from 12,000 PDFs with citations" },
          loesung: { de: "A · Azure AI Search (Hybrid + Semantic) als RAG-Quelle in Foundry", en: "A · Azure AI Search (Hybrid + Semantic) as RAG source in Foundry" }
        },
        {
          anforderung: { de: "Anforderung 4: Telefonnummern & E-Mails vor Archivierung schwärzen", en: "Req 4: Redact phone numbers & emails before archiving" },
          loesung: { de: "B · Azure AI Language PII Detection & Redaction", en: "B · Azure AI Language PII Detection & Redaction" }
        }
      ],
      optionen: [
        {
          key: "A",
          de: "Azure AI Search (Hybrid Search) an das Microsoft Foundry Modell anbinden",
          en: "Connect Azure AI Search (Hybrid Search) to the Microsoft Foundry model",
          richtig: true,
          erklaerung: {
            de: "Richtig: Hybrid Search findet exakte Ersatzteilnummern per BM25 und Fachfragen per Vektor, inklusive Dokumentverweis (Citation).",
            en: "Correct: Hybrid Search finds exact part codes via BM25 and technical queries via vectors with source citations."
          }
        },
        {
          key: "B",
          de: "Azure AI Language PII Detection mit automatischer Redaction einsetzen",
          en: "Use Azure AI Language PII Detection with automatic redaction",
          richtig: true,
          erklaerung: {
            de: "Richtig: PII Detection erkennt Telefonnummern und E-Mail-Adressen zuverlässig und liefert den geschwärzten Text für die Archivierung.",
            en: "Correct: PII Detection identifies phone numbers and email addresses and returns redacted text ready for archiving."
          }
        },
        {
          key: "C",
          de: "Azure AI Vision Spatial Analysis aktivieren",
          en: "Enable Azure AI Vision Spatial Analysis",
          richtig: false,
          erklaerung: {
            de: "Köder: Spatial Analysis wertet Kameravideos von Personenbewegungen aus.",
            en: "Distractor: Spatial Analysis analyzes camera video streams of people movement."
          }
        },
        {
          key: "D",
          de: "Ein Basismodell komplett neu mit den 12.000 PDFs feintunen, ohne Suchindex",
          en: "Fine-tune a base model on all 12,000 PDFs without a search index",
          richtig: false,
          erklaerung: {
            de: "Köder: Fine-Tuning liefert keine verlässlichen exakten Teilenummern oder Dokument-Zitate und veraltet bei jeder Handbuchänderung.",
            en: "Distractor: Fine-tuning does not provide reliable exact part numbers or citations and becomes stale on every manual update."
          }
        }
      ],
      merksatz: {
        de: "Große PDF-Bestände + exakte Teilenummern + Zitate → AI Search Hybrid RAG · Telefon/E-Mail schwärzen → AI Language PII.",
        en: "Large PDF corpus + exact part codes + citations → AI Search Hybrid RAG · Scrub phone/email → AI Language PII."
      },
      quellen: [
        {
          titel: "Azure AI Search as a knowledge source for RAG",
          url: "https://learn.microsoft.com/en-us/azure/search/retrieval-augmented-generation-overview",
          abgerufenAm: "2026-12-07"
        },
        {
          titel: "Personally Identifiable Information (PII) detection in Azure AI Language",
          url: "https://learn.microsoft.com/en-us/azure/ai-services/language-service/personally-identifiable-information/overview",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    },

    // =========================================================================
    // 22. GENAI & AGENTS — ZUORDNUNG (RAG vs. Fine-Tuning vs. Prompt Engineering vs. Content Safety)
    // =========================================================================
    {
      id: "ai103-agents-0004",
      pruefung: "AI-103",
      bereich: "Implement generative AI and agentic solutions",
      teilziel: "Choose between prompt engineering, RAG, fine-tuning, and safety filters",
      kompetenz: "genai-optimization-choice",
      schwierigkeit: "leicht",
      form: "zuordnung",
      fehlermuster: ["signalwort", "architektur_grenzen"],
      text: {
        de: "Ordnen Sie jede Optimierungsaufgabe in einer generativen KI-Anwendung der technisch passendsten Technik zu.",
        en: "Match each generative AI optimization requirement to the most suitable technique."
      },
      frage: {
        de: "Ordnen Sie jedem Ziel die beste Maßnahme zu.",
        en: "Assign the best technique to each target."
      },
      zuordnungQuellen: [
        { id: "opt-prompt", de: "System Prompt & Few-Shot-Beispiele", en: "System Prompt & Few-Shot examples" },
        { id: "opt-rag", de: "Retrieval-Augmented Generation (RAG)", en: "Retrieval-Augmented Generation (RAG)" },
        { id: "opt-ft", de: "Supervised Fine-Tuning", en: "Supervised Fine-Tuning" },
        { id: "opt-safety", de: "Azure AI Content Safety Filter + Blocklists", en: "Azure AI Content Safety filters + Blocklists" }
      ],
      zuordnungZiele: [
        {
          id: "g-1",
          de: "Stündlich aktualisierte Produktpreise und Richtlinien ohne Neutraining in Antworten einbinden",
          en: "Include hourly updated product prices and policies in answers without retraining",
          richtigQuelleId: "opt-rag",
          erklaerung: {
            de: "RAG lädt aktuelle Fakten zur Laufzeit aus dem Suchindex in den Prompt.",
            en: "RAG injects fresh facts from a search index into the prompt at inference time."
          }
        },
        {
          id: "g-2",
          de: "Schnell und ohne Trainingskosten ein festes Antwortformat anhand von 3 Beispielen vorgeben",
          en: "Quickly enforce a consistent output format with 3 examples and zero training cost",
          richtigQuelleId: "opt-prompt",
          erklaerung: {
            de: "System Prompt + Few-Shot ist der erste, kostengünstigste Hebel für Format und Struktur.",
            en: "System prompts with few-shot examples are the fastest, cheapest first step for output structure."
          }
        },
        {
          id: "g-3",
          de: "Einen sehr spezifischen Fachstil über Tausende Beispiele dauerhaft im Modell verankern und Prompt-Tokens sparen",
          en: "Internalize a specialized tone across thousands of examples and reduce prompt tokens",
          richtigQuelleId: "opt-ft",
          erklaerung: {
            de: "Fine-Tuning lohnt sich für konsistenten Stil/Verhalten bei großem Beispielsatz und reduziert lange System-Prompts.",
            en: "Fine-tuning embeds consistent style/behavior from large datasets and shortens prompts."
          }
        },
        {
          id: "g-4",
          de: "Hassrede blockieren und bestimmte vertrauliche interne Projektnamen zuverlässig herausfiltern",
          en: "Block hate speech and reliably filter specific confidential internal project codenames",
          richtigQuelleId: "opt-safety",
          erklaerung: {
            de: "Content Safety kombiniert Kategorien-Filter (Hate/Violence/Self-Harm/Sexual) mit benutzerdefinierten Blocklists.",
            en: "Content Safety combines category severity filters with custom blocklists."
          }
        }
      ],
      merksatz: {
        de: "Reihenfolge bei GenAI-Optimierung: Prompt/Few-Shot → RAG (Fakten) → Fine-Tuning (Stil/Spezialverhalten) · Leitplanken → Content Safety.",
        en: "GenAI optimization ladder: Prompt/Few-Shot → RAG (facts) → Fine-Tuning (style/behavior) · Guardrails → Content Safety."
      },
      quellen: [
        {
          titel: "Optimize generative AI model performance (RAG vs. Fine-tuning)",
          url: "https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/optimize-model-performance",
          abgerufenAm: "2026-12-07"
        }
      ],
      pruefstand: PRUEFSTAND_STANDARD
    }
  ]
};

export const STARTER_PACKS_BY_EXAM = Object.freeze({
  "AI-103": AI103_STARTER_PACK
});
