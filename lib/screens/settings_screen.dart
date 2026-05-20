import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/agent_provider.dart';
import '../utils/theme.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Consumer<AgentProvider>(
      builder: (context, agent, _) {
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Arquitetura do Agente
            _buildSection(
              'Arquitetura do Agente',
              Icons.architecture_rounded,
              AppTheme.accentCyan,
              [
                _ArchitectureItem(
                  title: 'Maquina de Estados (FSM)',
                  description:
                      'O agente opera por estados, nao por sequencia fixa. Cada estado decide o proximo passo baseado no que observa na tela.',
                  icon: Icons.account_tree_rounded,
                ),
                _ArchitectureItem(
                  title: 'Modulo de Visao (IA)',
                  description:
                      'Usa GPT-4 Vision ou similar para interpretar screenshots de pop-ups, mensagens e telas inesperadas.',
                  icon: Icons.visibility_rounded,
                ),
                _ArchitectureItem(
                  title: 'Motor de Regras',
                  description:
                      'Regras configuraveis que mapeiam padroes de texto/pop-up para acoes especificas do agente.',
                  icon: Icons.rule_rounded,
                ),
                _ArchitectureItem(
                  title: 'Executor (Playwright)',
                  description:
                      'Controla o navegador real via Playwright, executando cliques, preenchimentos e navegacao.',
                  icon: Icons.mouse_rounded,
                ),
                _ArchitectureItem(
                  title: 'Supervisor Humano',
                  description:
                      'Modo supervisionado pede aprovacao antes de acoes criticas. Modo autonomo opera sozinho.',
                  icon: Icons.supervised_user_circle_rounded,
                ),
              ],
            ),
            const SizedBox(height: 20),

            // Stack Tecnica
            _buildSection(
              'Stack Tecnica Recomendada',
              Icons.layers_rounded,
              AppTheme.accentGreen,
              [
                _TechItem(
                    tech: 'Python 3.11+', desc: 'Linguagem principal do agente'),
                _TechItem(
                    tech: 'Playwright', desc: 'Automacao de navegador'),
                _TechItem(
                    tech: 'OpenAI GPT-4 Vision',
                    desc: 'Interpretacao de telas e pop-ups'),
                _TechItem(
                    tech: 'FastAPI', desc: 'API REST para o painel Flutter'),
                _TechItem(
                    tech: 'SQLite / PostgreSQL',
                    desc: 'Banco de dados para leads e logs'),
                _TechItem(
                    tech: 'Flutter', desc: 'Painel de controle mobile/web'),
                _TechItem(
                    tech: 'Redis (opcional)',
                    desc: 'Fila de tarefas em tempo real'),
              ],
            ),
            const SizedBox(height: 20),

            // Plano de Desenvolvimento
            _buildSection(
              'Plano de Desenvolvimento',
              Icons.timeline_rounded,
              AppTheme.accentPurple,
              [
                _PhaseItem(
                  phase: 'Fase 1 - Fundacao',
                  weeks: 'Semanas 1-2',
                  items: [
                    'Configurar Playwright + navegador',
                    'Criar maquina de estados basica',
                    'Login automatico no sistema principal',
                    'Sistema de logs e screenshots',
                  ],
                ),
                _PhaseItem(
                  phase: 'Fase 2 - Inteligencia',
                  weeks: 'Semanas 3-4',
                  items: [
                    'Integrar GPT-4 Vision para pop-ups',
                    'Implementar motor de regras',
                    'Consulta ao sistema auxiliar',
                    'Tratamento de excecoes conhecidas',
                  ],
                ),
                _PhaseItem(
                  phase: 'Fase 3 - Automacao',
                  weeks: 'Semanas 5-6',
                  items: [
                    'Fluxo completo de simulacao',
                    'Copia de valores entre sistemas',
                    'Modo supervisionado funcionando',
                    'Painel Flutter conectado via API',
                  ],
                ),
                _PhaseItem(
                  phase: 'Fase 4 - Producao',
                  weeks: 'Semanas 7-8',
                  items: [
                    'Modo autonomo com seguranca',
                    'Monitoramento em tempo real',
                    'Relatorios e metricas',
                    'Testes e estabilidade',
                  ],
                ),
              ],
            ),
            const SizedBox(height: 20),

            // Info de versao
            Center(
              child: Column(
                children: [
                  Text(
                    'Lead Activator v1.0.0',
                    style: TextStyle(
                      color: AppTheme.textMuted,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Painel de Controle do Agente de IA',
                    style: TextStyle(
                      color: AppTheme.textMuted,
                      fontSize: 10,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
          ],
        );
      },
    );
  }

  Widget _buildSection(
      String title, IconData icon, Color color, List<Widget> children) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(icon, color: color, size: 20),
            const SizedBox(width: 8),
            Text(
              title,
              style: TextStyle(
                color: AppTheme.textPrimary,
                fontSize: 16,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        ...children,
      ],
    );
  }
}

class _ArchitectureItem extends StatelessWidget {
  final String title;
  final String description;
  final IconData icon;

  const _ArchitectureItem({
    required this.title,
    required this.description,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: AppTheme.accentCyan.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(icon, color: AppTheme.accentCyan, size: 18),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    color: AppTheme.textPrimary,
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  description,
                  style: TextStyle(
                    color: AppTheme.textSecondary,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TechItem extends StatelessWidget {
  final String tech;
  final String desc;

  const _TechItem({required this.tech, required this.desc});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        children: [
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(
              color: AppTheme.accentGreen,
              shape: BoxShape.circle,
            ),
          ),
          const SizedBox(width: 10),
          Text(
            tech,
            style: TextStyle(
              color: AppTheme.accentGreen,
              fontWeight: FontWeight.w600,
              fontSize: 12,
            ),
          ),
          const SizedBox(width: 8),
          Text(
            desc,
            style: TextStyle(color: AppTheme.textMuted, fontSize: 11),
          ),
        ],
      ),
    );
  }
}

class _PhaseItem extends StatelessWidget {
  final String phase;
  final String weeks;
  final List<String> items;

  const _PhaseItem({
    required this.phase,
    required this.weeks,
    required this.items,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                phase,
                style: TextStyle(
                  color: AppTheme.accentPurple,
                  fontWeight: FontWeight.w700,
                  fontSize: 13,
                ),
              ),
              const Spacer(),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.accentPurple.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  weeks,
                  style: TextStyle(
                    color: AppTheme.accentPurple,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ...items.map((item) => Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Row(
                  children: [
                    Icon(Icons.chevron_right_rounded,
                        color: AppTheme.textMuted, size: 14),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        item,
                        style: TextStyle(
                          color: AppTheme.textSecondary,
                          fontSize: 11,
                        ),
                      ),
                    ),
                  ],
                ),
              )),
        ],
      ),
    );
  }
}
