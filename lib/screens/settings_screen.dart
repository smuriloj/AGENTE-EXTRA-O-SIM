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
            // Status geral da Etapa 2
            _buildEtapaStatus(),
            const SizedBox(height: 16),

            // Modulos implementados
            _buildSection(
              'Modulos Implementados',
              Icons.extension_rounded,
              AppTheme.accentGreen,
              agent.moduleStatuses.map((m) => _ModuleItem(module: m)).toList(),
            ),
            const SizedBox(height: 16),

            // Arquitetura OODA
            _buildSection(
              'Arquitetura do Agente',
              Icons.architecture_rounded,
              AppTheme.accentCyan,
              [
                _ArchitectureItem(
                  title: 'Ciclo OODA (Observe-Orient-Decide-Act)',
                  description:
                      'Screenshot (Vision) -> Interpretar (GPT-4o) -> Decidir (Rule Engine) -> Executar (Playwright)',
                  icon: Icons.loop_rounded,
                  status: 'Producao',
                ),
                _ArchitectureItem(
                  title: 'Maquina de Estados (21 FSM)',
                  description:
                      'O agente opera por 21 estados, nao por sequencia fixa. Cada estado decide o proximo passo.',
                  icon: Icons.account_tree_rounded,
                  status: 'Producao',
                ),
                _ArchitectureItem(
                  title: 'Motor de Regras (20 regras)',
                  description:
                      '9 regras genericas + 11 BMG-especificas com regex multi-padrao e pontuacao.',
                  icon: Icons.rule_rounded,
                  status: 'Producao',
                ),
                _ArchitectureItem(
                  title: 'Vision Module (GPT-4o)',
                  description:
                      '6 prompts BMG: generic, extract_products, extract_client_info, check_simular, find_element, detect_popup',
                  icon: Icons.visibility_rounded,
                  status: 'Producao',
                ),
                _ArchitectureItem(
                  title: 'Anti-Detection System',
                  description:
                      'Bezier mouse curves, Gaussian typing, fingerprint evasion (WebGL, plugins, navigator), reCAPTCHA v3 warmup',
                  icon: Icons.shield_rounded,
                  status: 'Producao',
                ),
                _ArchitectureItem(
                  title: 'Recovery System',
                  description:
                      'Nivel 1: reload pagina. Nivel 2: re-login completo + re-selecionar balde. Deteccao de sessao expirada.',
                  icon: Icons.restore_rounded,
                  status: 'Producao',
                ),
              ],
            ),
            const SizedBox(height: 16),

            // Stack Tecnica Real
            _buildSection(
              'Stack Tecnica',
              Icons.layers_rounded,
              AppTheme.accentBlue,
              [
                _TechItem(tech: 'Python 3.11+', desc: 'Agente principal', ready: true),
                _TechItem(tech: 'Playwright (Chrome)', desc: 'Automacao real de navegador', ready: true),
                _TechItem(tech: 'OpenAI GPT-4o Vision', desc: 'Interpretacao de telas (6 prompts)', ready: true),
                _TechItem(tech: 'openpyxl', desc: 'Excel BALDES.xlsx (11 colunas A-K)', ready: true),
                _TechItem(tech: 'python-dotenv', desc: 'Configuracao via .env', ready: true),
                _TechItem(tech: 'Flutter + Provider', desc: 'Painel de controle web/mobile', ready: true),
                _TechItem(tech: 'CAS Auth + SHA-256', desc: 'Login portal BMG com crypto JS', ready: true),
              ],
            ),
            const SizedBox(height: 16),

            // Fluxo BMG Portal
            _buildSection(
              'Fluxo Portal BMG',
              Icons.route_rounded,
              AppTheme.accentPurple,
              [
                _FlowStep(step: '1', label: 'Login CAS', desc: 'CPF + senha (SHA-256 client-side) + reCAPTCHA v3 warmup'),
                _FlowStep(step: '2', label: 'Pular Biometria', desc: 'Regra R015: clicar PULAR na validacao biometrica'),
                _FlowStep(step: '3', label: 'Selecionar Balde', desc: 'Credito na Conta -> CNC Novo (sidebar)'),
                _FlowStep(step: '4', label: 'Fechar Popups', desc: '3 estrategias: seletores + Vision+Rules + click outside'),
                _FlowStep(step: '5', label: 'Verificar Dados', desc: 'Vision check_simular: campos preenchidos? -> SIMULAR'),
                _FlowStep(step: '6', label: 'Extrair Produtos', desc: 'Vision extract_products: nome, valor, parcelas'),
                _FlowStep(step: '7', label: 'Salvar Excel', desc: 'ExcelManager: Nome(A), CPF(B), Produtos(C-K), dedup CPF'),
                _FlowStep(step: '8', label: 'DESISTIR + Proximo', desc: 'Click DESISTIR, confirmar dialog, proximo cliente'),
              ],
            ),
            const SizedBox(height: 16),

            // Configuracao do agente
            _buildConfigSection(),
            const SizedBox(height: 20),

            // Info de versao
            Center(
              child: Column(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                    decoration: BoxDecoration(
                      color: AppTheme.accentGreen.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(
                        color: AppTheme.accentGreen.withValues(alpha: 0.3),
                      ),
                    ),
                    child: Text(
                      'ETAPA 2 COMPLETA',
                      style: TextStyle(
                        color: AppTheme.accentGreen,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Extrator CNC v2.0.0',
                    style: TextStyle(
                      color: AppTheme.textMuted,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Agente IA de Producao - Portal BMG',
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

  Widget _buildEtapaStatus() {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [
            AppTheme.accentGreen.withValues(alpha: 0.12),
            AppTheme.accentCyan.withValues(alpha: 0.08),
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.accentGreen.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppTheme.accentGreen.withValues(alpha: 0.2),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(Icons.verified_rounded,
                    color: AppTheme.accentGreen, size: 24),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Etapa 2: Producao',
                      style: TextStyle(
                        color: AppTheme.textPrimary,
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Todos os modulos integrados e testados',
                      style: TextStyle(
                        color: AppTheme.accentGreen,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          // Progress indicators
          _StatusRow(label: 'VisionModule (GPT-4o real)', done: true),
          _StatusRow(label: 'RuleEngine (20 regras BMG)', done: true),
          _StatusRow(label: 'AntiDetection (Bezier + fingerprint)', done: true),
          _StatusRow(label: 'BMGFlowExecutor (fluxo completo)', done: true),
          _StatusRow(label: 'ExcelManager (testado com BALDES.xlsx)', done: true),
          _StatusRow(label: 'Recovery system (reload + re-login)', done: true),
          _StatusRow(label: 'Agent.py refatorado (BMGFlowExecutor)', done: true),
          _StatusRow(label: 'Flutter Dashboard (status real)', done: true),
        ],
      ),
    );
  }

  Widget _buildConfigSection() {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.settings_rounded,
                  color: AppTheme.accentYellow, size: 18),
              const SizedBox(width: 8),
              Text(
                'Configuracao (.env)',
                style: TextStyle(
                  color: AppTheme.textPrimary,
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          _ConfigItem(configKey: 'OPENAI_API_KEY', value: 'sk-...', masked: true),
          _ConfigItem(configKey: 'BMG_USERNAME', value: '046960.195-78', masked: false),
          _ConfigItem(configKey: 'BALDE_NIVEL_1', value: 'Credito na Conta', masked: false),
          _ConfigItem(configKey: 'BALDE_NIVEL_2', value: 'CNC Novo', masked: false),
          _ConfigItem(configKey: 'MAX_CLIENTS', value: '50', masked: false),
          _ConfigItem(configKey: 'MAX_SESSION_MIN', value: '80', masked: false),
          _ConfigItem(configKey: 'HEADLESS', value: 'false', masked: false),
        ],
      ),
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
                fontSize: 15,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        ...children,
      ],
    );
  }
}

class _StatusRow extends StatelessWidget {
  final String label;
  final bool done;

  const _StatusRow({required this.label, required this.done});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        children: [
          Icon(
            done ? Icons.check_circle_rounded : Icons.radio_button_unchecked,
            color: done ? AppTheme.accentGreen : AppTheme.textMuted,
            size: 16,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                color: done ? AppTheme.textPrimary : AppTheme.textMuted,
                fontSize: 12,
                fontWeight: done ? FontWeight.w500 : FontWeight.normal,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _ModuleItem extends StatelessWidget {
  final ModuleStatus module;

  const _ModuleItem({required this.module});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: module.isReady
                  ? AppTheme.accentGreen.withValues(alpha: 0.12)
                  : AppTheme.accentRed.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(
              module.isReady
                  ? Icons.check_circle_rounded
                  : Icons.error_outline_rounded,
              color: module.isReady ? AppTheme.accentGreen : AppTheme.accentRed,
              size: 18,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(
                      module.name,
                      style: TextStyle(
                        color: AppTheme.textPrimary,
                        fontWeight: FontWeight.w600,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 5, vertical: 1),
                      decoration: BoxDecoration(
                        color: AppTheme.accentCyan.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(4),
                      ),
                      child: Text(
                        'v${module.version}',
                        style: TextStyle(
                          color: AppTheme.accentCyan,
                          fontSize: 9,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 2),
                Text(
                  module.description,
                  style: TextStyle(
                    color: AppTheme.textMuted,
                    fontSize: 10,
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

class _ArchitectureItem extends StatelessWidget {
  final String title;
  final String description;
  final IconData icon;
  final String status;

  const _ArchitectureItem({
    required this.title,
    required this.description,
    required this.icon,
    required this.status,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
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
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        title,
                        style: TextStyle(
                          color: AppTheme.textPrimary,
                          fontWeight: FontWeight.w600,
                          fontSize: 12,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: AppTheme.accentGreen.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Text(
                        status,
                        style: TextStyle(
                          color: AppTheme.accentGreen,
                          fontSize: 8,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  description,
                  style: TextStyle(
                    color: AppTheme.textSecondary,
                    fontSize: 10,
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
  final bool ready;

  const _TechItem({
    required this.tech,
    required this.desc,
    required this.ready,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        children: [
          Icon(
            ready ? Icons.check_circle_rounded : Icons.pending_rounded,
            color: ready ? AppTheme.accentGreen : AppTheme.textMuted,
            size: 14,
          ),
          const SizedBox(width: 8),
          Text(
            tech,
            style: TextStyle(
              color: AppTheme.accentBlue,
              fontWeight: FontWeight.w600,
              fontSize: 11,
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              desc,
              style: TextStyle(color: AppTheme.textMuted, fontSize: 10),
            ),
          ),
        ],
      ),
    );
  }
}

class _FlowStep extends StatelessWidget {
  final String step;
  final String label;
  final String desc;

  const _FlowStep({
    required this.step,
    required this.label,
    required this.desc,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 24,
            height: 24,
            decoration: BoxDecoration(
              color: AppTheme.accentPurple.withValues(alpha: 0.15),
              borderRadius: BorderRadius.circular(6),
            ),
            child: Center(
              child: Text(
                step,
                style: TextStyle(
                  color: AppTheme.accentPurple,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: TextStyle(
                    color: AppTheme.textPrimary,
                    fontWeight: FontWeight.w600,
                    fontSize: 11,
                  ),
                ),
                Text(
                  desc,
                  style: TextStyle(
                    color: AppTheme.textMuted,
                    fontSize: 10,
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

class _ConfigItem extends StatelessWidget {
  final String configKey;
  final String value;
  final bool masked;

  const _ConfigItem({
    required this.configKey,
    required this.value,
    required this.masked,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        children: [
          SizedBox(
            width: 130,
            child: Text(
              configKey,
              style: TextStyle(
                color: AppTheme.accentCyan,
                fontSize: 10,
                fontFamily: 'monospace',
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          Expanded(
            child: Text(
              masked ? '********' : value,
              style: TextStyle(
                color: AppTheme.textSecondary,
                fontSize: 10,
                fontFamily: 'monospace',
              ),
            ),
          ),
        ],
      ),
    );
  }
}
