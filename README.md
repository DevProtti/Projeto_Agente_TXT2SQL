# Fluxo do Agente SQL

Este documento descreve o fluxo de execução do agente SQL com IA para processamento de queries e conversação.

## Diagrama do Fluxo

```mermaid
graph TB
    START(["START"])
    END1(["END"])
    END2(["END"])
    
    planner["Planner<br/>(Detecção de Intenção)"]
    conversation["Conversation Node<br/>(Conversa Padrão)"]
    search_engineer["Search Engineer<br/>(Busca Schema DB)"]
    sql_writer["SQL Writer<br/>(Geração de SQL)"]
    qa_engineer["QA Engineer<br/>(Validação SQL)"]
    chief_dba["Chief DBA<br/>(Revisão & Feedback)"]
    execute_query["Execute Query<br/>(Preparação Execução)"]
    tools[("Tools<br/>(ToolNode MCP)")]
    interpret_results["Interpret Results<br/>(Interpretação & Análise)"]
    
    check_intent{"Intent?"}
    check_sql{"Tem SQL?"}
    check_accepted{"SQL Aceito?"}
    
    START --> planner
    planner --> check_intent
    
    check_intent -->|Query| search_engineer
    check_intent -->|Conversation| conversation
    
    conversation --> END1
    
    search_engineer --> sql_writer
    sql_writer --> check_sql
    
    check_sql -->|Sim| qa_engineer
    check_sql -->|Não<br/>METADATA| interpret_results
    
    qa_engineer --> check_accepted
    
    check_accepted -->|Aceito OU<br/>Max Revisões| execute_query
    check_accepted -->|Rejeitado| chief_dba
    
    chief_dba -->|Feedback| sql_writer
    
    execute_query --> tools
    tools --> interpret_results
    
    interpret_results --> END2
    
    %% ============================================
    %% ESTILOS PERSONALIZADOS
    %% ============================================
    
    %% Nós START/END
    classDef startEndStyle fill:#2d3748,stroke:#1a202c,stroke-width:4px,color:#fff,font-weight:bold,font-size:14px
    
    %% Nó Planner (Roxo)
    classDef plannerStyle fill:#667eea,stroke:#5a67d8,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó Conversation (Verde)
    classDef conversationStyle fill:#48bb78,stroke:#38a169,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó Search Engineer (Amarelo)
    classDef engineerStyle fill:#ecc94b,stroke:#d69e2e,stroke-width:3px,color:#2d3748,font-weight:bold,font-size:13px
    
    %% Nó SQL Writer (Laranja)
    classDef sqlWriterStyle fill:#ed8936,stroke:#dd6b20,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó QA Engineer (Laranja Claro)
    classDef qaStyle fill:#f6ad55,stroke:#ed8936,stroke-width:3px,color:#2d3748,font-weight:bold,font-size:13px
    
    %% Nó Chief DBA (Vermelho)
    classDef dbaStyle fill:#fc8181,stroke:#f56565,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó Execute Query (Azul)
    classDef executeStyle fill:#4299e1,stroke:#3182ce,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó Tools (Azul Esverdeado - Cilindro)
    classDef toolsStyle fill:#38b2ac,stroke:#319795,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Nó Interpret Results (Roxo Claro)
    classDef interpretStyle fill:#9f7aea,stroke:#805ad5,stroke-width:3px,color:#fff,font-weight:bold,font-size:13px
    
    %% Decisões (Losango Rosa)
    classDef decisionStyle fill:#ed64a6,stroke:#d53f8c,stroke-width:3px,color:#fff,font-weight:bold,font-size:12px
    
    %% ============================================
    %% APLICAR CLASSES
    %% ============================================
    
    class START,END1,END2 startEndStyle
    class planner plannerStyle
    class conversation conversationStyle
    class search_engineer engineerStyle
    class sql_writer sqlWriterStyle
    class qa_engineer qaStyle
    class chief_dba dbaStyle
    class execute_query executeStyle
    class tools toolsStyle
    class interpret_results interpretStyle
    class check_intent,check_sql,check_accepted decisionStyle
```

## Descrição dos Nós

### 1. **Planner** (Roxo)
Nó inicial que detecta a intenção do usuário:
- `query`: Pergunta que requer consulta ao banco de dados
- `conversation`: Conversa casual/padrão

### 2. **Conversation Node** (Verde)
Processa conversas padrão sem necessidade de consulta SQL.

### 3. **Search Engineer** (Amarelo)
Busca e carrega o schema do banco de dados PostgreSQL.

### 4. **SQL Writer** (Laranja)
Gera a query SQL baseada na pergunta do usuário e no schema do banco.
- Pode retornar SQL ou `METADATA_QUERY` para perguntas sobre estrutura.

### 5. **QA Engineer** (Laranja Claro)
Valida se a SQL gerada responde corretamente à pergunta do usuário.

### 6. **Chief DBA** (Vermelho)
Fornece feedback detalhado para melhorar a query SQL quando rejeitada.

### 7. **Execute Query** (Azul)
Prepara a mensagem para execução da query usando as ferramentas MCP.

### 8. **Tools** (Azul Esverdeado)
ToolNode que executa a query SQL no banco de dados PostgreSQL.

### 9. **Interpret Results** (Roxo Claro)
Interpreta os resultados em linguagem natural e sugere ações.

## Fluxos Principais

### Fluxo de Conversa
```
START → Planner → Conversation → END
```

### Fluxo de Query SQL (Sucesso)
```
START → Planner → Search Engineer → SQL Writer → QA Engineer → Execute Query → Tools → Interpret Results → END
```

### Fluxo com Revisão
```
SQL Writer → QA Engineer → Chief DBA → SQL Writer (loop até aprovação)
```

### Fluxo de Metadata
```
SQL Writer → Interpret Results (sem execução SQL)
```

## Legenda de Cores

| Cor | Tipo de Nó | Função |
|-----|------------|--------|
| 🟦 Cinza Escuro | START/END | Pontos de entrada e saída |
| 🟣 Roxo | Planner | Roteamento de intenção |
| 🟢 Verde | Conversation | Conversa padrão |
| 🟡 Amarelo | Search Engineer | Busca de schema |
| 🟠 Laranja | SQL Writer | Geração de SQL |
| 🟡 Laranja Claro | QA Engineer | Validação |
| 🔴 Vermelho | Chief DBA | Revisão |
| 🔵 Azul | Execute Query | Execução |
| 🟦 Azul Esverdeado | Tools | Ferramentas MCP |
| 🟣 Roxo Claro | Interpret Results | Interpretação |
| 🌸 Rosa | Decisões | Pontos de decisão |