# Documentação do Projeto: EsporteFY
**Avaliação P2 - Documentação**

---

## 1. Introdução

*   **Objetivo do projeto:** O EsporteFY tem como objetivo centralizar o gerenciamento de práticas esportivas, permitindo que usuários encontrem quadras, organizem partidas e interajam socialmente em uma única plataforma.
*   **Problema resolvido:** Resolve a fragmentação na organização de esportes amadores, onde a busca por locais disponíveis e a formação de grupos de jogadores costumam ocorrer de forma desorganizada via mensagens ou ligações.
*   **Contexto do sistema:** O sistema é uma aplicação web moderna que integra funcionalidades de rede social com gestão de reservas, operando em uma arquitetura híbrida de microserviços (Django + FastAPI).
*   **Justificativa:** A necessidade de fomentar a saúde e o lazer através da tecnologia, aplicando práticas de DevOps para garantir que a plataforma seja escalável, segura e de fácil manutenção.

---

## 2. Descrição do Sistema

*   **Funcionalidades principais:**
    *   **Gestão de Perfis:** Cadastro completo com esportes de preferência e histórico.
    *   **Busca de Quadras:** Localização de arenas esportivas com filtros por esporte.
    *   **Organização de Partidas:** Criação de eventos públicos ou privados, controle de presença e chat em tempo real.
    *   **Feed Social:** Compartilhamento de atividades, fotos de partidas e interação entre atletas.
    *   **Painel Administrativo:** Gestão de conteúdo e moderação.
*   **Público-alvo:** Atletas amadores, grupos de amigos que praticam esportes regularmente e proprietários de quadras/arenas esportivas.
*   **Tecnologias utilizadas:**
    *   **Backend:** Django (Framework principal) e FastAPI (Chat em tempo real).
    *   **Frontend:** Bootstrap 5, JavaScript Vanilla e Templates Django.
    *   **Banco de Dados:** PostgreSQL (Dados relacionais).
    *   **Cache/Mensageria:** Redis (Pub/Sub do chat e cache de sessões).
    *   **Servidor Web:** Nginx (Proxy Reverso) e Gunicorn/Uvicorn.

---

## 3. Práticas DevOps Utilizadas

*   **Controle de versão:** Uso do **Git** para versionamento local e **GitHub** como repositório centralizado, utilizando fluxo de branchs para organização do desenvolvimento.
*   **Integração Contínua (CI):** Implementação de **GitHub Actions** para execução automatizada de testes unitários e linters a cada novo Pull Request, garantindo a qualidade do código.
*   **Deploy Contínuo (CD):** O processo de implantação é automatizado via scripts que realizam o pull da nova versão e o restart controlado dos containers em ambiente de staging/produção.
*   **Containers:** Utilização de **Docker** e **Docker Compose** para orquestrar quatro serviços principais: `web` (Django), `chat` (FastAPI), `db` (Postgres) e `redis`. Isso garante que o ambiente de desenvolvimento seja idêntico ao de produção.
*   **Automação:** Criação de scripts de gerenciamento como o `popular_banco.py`, que automatiza o seed do banco de dados, criação de superusuários e configuração de APIs sociais com um único comando.

---

## 4. Monitoramento e Observabilidade

O sistema utiliza os seguintes mecanismos de monitoramento:
*   **Logs Centralizados:** Coleta de logs de todos os serviços (Nginx, Django, FastAPI) através do Docker, facilitando a depuração de erros em tempo real.
*   **Métricas de Performance:** Monitoramento do tempo de resposta das requisições via Nginx e carga do banco de dados PostgreSQL.
*   **Health Checks:** Verificações automáticas de status dos containers para garantir que todos os serviços estejam operantes.

---

## 5. Segurança da Aplicação

A segurança foi priorizada através de:
*   **Headers de Segurança:** Implementação de `SecurityHeadersMiddleware` para forçar políticas de CSP (Content Security Policy), HSTS e proteção contra Clickjacking.
*   **Conformidade LGPD:** Sistema de consentimento de cookies e termos de uso, além de ferramentas para exportação de dados pessoais pelo usuário.
*   **Proteção de Formulários:** Uso de **reCAPTCHA v3** em logins e cadastros para evitar ataques de bots.
*   **Criptografia:** Dados sensíveis e conteúdos de chat são protegidos via encriptação de ponta a ponta no banco de dados.

---

## 6. Performance e Escalabilidade

*   **Escalabilidade Horizontal:** A arquitetura baseada em containers permite escalar o serviço de `web` ou `chat` de forma independente conforme a demanda.
*   **Eficiência de Cache:** Uso do Redis para reduzir a carga no banco de dados principal e acelerar a entrega de mensagens em tempo real.
*   **Proxy Reverso:** O Nginx gerencia a carga e serve arquivos estáticos de forma otimizada, liberando os servidores de aplicação para processarem apenas a lógica de negócio.

---

## 7. Manual Simplificado do Usuário

1.  **Cadastro:** Acesse a tela de registro ou utilize o login social (Google/GitHub) para criar sua conta.
2.  **Configuração:** Complete seu perfil com seu esporte favorito para receber recomendações.
3.  **Busca:** No menu "Quadras", pesquise locais disponíveis na sua região.
4.  **Partidas:** Clique em "Criar Partida", defina o horário e convide amigos.
5.  **Interação:** Use o feed para postar fotos do jogo e o chat da partida para combinar os detalhes.

---

## 8. Conclusão

*   **Resultados do projeto:** O EsporteFY demonstrou ser uma ferramenta robusta e funcional, integrando tecnologias modernas para resolver um problema real de comunidade.
*   **Contribuição da disciplina:** O desenvolvimento permitiu a aplicação prática de conceitos complexos de DevOps, como orquestração de containers e automação de deploys.
*   **Importância das práticas DevOps:** A adoção destas práticas reduziu o tempo de configuração do ambiente e garantiu a resiliência do sistema, provando-se essencial para qualquer projeto de software profissional.
