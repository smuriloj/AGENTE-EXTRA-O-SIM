import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/agent_provider.dart';
import '../utils/theme.dart';
import '../widgets/stat_card.dart';
import '../widgets/state_flow_widget.dart';
import '../widgets/log_list_widget.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Consumer<AgentProvider>(
      builder: (context, agent, _) {
        return SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Header com controles
              _buildHeader(context, agent),
              const SizedBox(height: 16),

              // Alerta de aprovacao
              if (agent.awaitingApproval) _buildApprovalBanner(context, agent),

              // Estado atual do agente
              StateFlowWidget(currentState: agent.currentState),
              const SizedBox(height: 12),

              // Lead atual
              if (agent.currentLead != null) _buildCurrentLead(agent),
              if (agent.currentLead != null) const SizedBox(height: 12),

              // Estatisticas
              _buildStatsGrid(agent),
              const SizedBox(height: 12),

              // AI Vision Stats
              _buildVisionPanel(agent),
              const SizedBox(height: 12),

              // Modulos do agente
              _buildModulesPanel(agent),
              const SizedBox(height: 12),

              // Logs recentes
              _buildLogsSection(agent),
            ],
          ),
        );
      },
    );
  }

  Widget _buildHeader(BuildContext context, AgentProvider agent) {
    return Row(
      children: [
        // Indicador de status
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: agent.isRunning
                ? AppTheme.accentGreen
                : agent.isPaused
                    ? AppTheme.accentYellow
                    : AppTheme.accentRed,
            boxShadow: [
              BoxShadow(
                color: (agent.isRunning
                        ? AppTheme.accentGreen
                        : agent.isPaused
                            ? AppTheme.accentYellow
                            : AppTheme.accentRed)
                    .withValues(alpha: 0.5),
                blurRadius: 8,
              ),
            ],
          ),
        ),
        const SizedBox(width: 10),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              agent.mode.label,
              style: TextStyle(
                color: AppTheme.textPrimary,
                fontSize: 14,
                fontWeight: FontWeight.w600,
              ),
            ),
            Text(
              'Fila: ${agent.queueLength} leads | ${agent.activeRulesCount} regras ativas',
              style: TextStyle(
                color: AppTheme.textMuted,
                fontSize: 11,
              ),
            ),
          ],
        ),
        const Spacer(),
        // Botoes de controle
        if (agent.mode == AgentMode.stopped) ...[
          _ControlButton(
            icon: Icons.play_arrow_rounded,
            label: 'Supervisionar',
            color: AppTheme.accentYellow,
            onTap: () => agent.startAgent(AgentMode.supervised),
          ),
          const SizedBox(width: 8),
          _ControlButton(
            icon: Icons.rocket_launch_rounded,
            label: 'Autonomo',
            color: AppTheme.accentGreen,
            onTap: () => agent.startAgent(AgentMode.autonomous),
          ),
        ] else ...[
          if (agent.isPaused)
            _ControlButton(
              icon: Icons.play_arrow_rounded,
              label: 'Retomar',
              color: AppTheme.accentGreen,
              onTap: () => agent.resumeAgent(),
            )
          else
            _ControlButton(
              icon: Icons.pause_rounded,
              label: 'Pausar',
              color: AppTheme.accentYellow,
              onTap: () => agent.pauseAgent(),
            ),
          const SizedBox(width: 8),
          _ControlButton(
            icon: Icons.stop_rounded,
            label: 'Parar',
            color: AppTheme.accentRed,
            onTap: () => agent.stopAgent(),
          ),
        ],
      ],
    );
  }

  Widget _buildApprovalBanner(BuildContext context, AgentProvider agent) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.accentYellow.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.accentYellow.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.warning_amber_rounded,
                  color: AppTheme.accentYellow, size: 20),
              const SizedBox(width: 8),
              Text(
                'AGUARDANDO APROVACAO',
                style: TextStyle(
                  color: AppTheme.accentYellow,
                  fontWeight: FontWeight.w700,
                  fontSize: 13,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            agent.pendingAction,
            style: TextStyle(color: AppTheme.textPrimary, fontSize: 13),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  onPressed: () => agent.approveAction(),
                  icon: const Icon(Icons.check_rounded, size: 18),
                  label: const Text('Aprovar'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppTheme.accentGreen,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10)),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => agent.rejectAction(),
                  icon: const Icon(Icons.close_rounded, size: 18),
                  label: const Text('Rejeitar'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppTheme.accentRed,
                    side: BorderSide(color: AppTheme.accentRed),
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10)),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildCurrentLead(AgentProvider agent) {
    final lead = agent.currentLead!;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.accentCyan.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.accentCyan.withValues(alpha: 0.3)),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: AppTheme.accentCyan.withValues(alpha: 0.15),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(Icons.person_rounded,
                color: AppTheme.accentCyan, size: 24),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Processando Agora',
                  style: TextStyle(
                      color: AppTheme.accentCyan,
                      fontSize: 10,
                      fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 2),
                Text(
                  lead.name,
                  style: TextStyle(
                    color: AppTheme.textPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                Text(
                  '${lead.id} | ${lead.cpf}',
                  style: TextStyle(
                    color: AppTheme.textMuted,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            width: 28,
            height: 28,
            child: CircularProgressIndicator(
              strokeWidth: 2.5,
              color: AppTheme.accentCyan,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStatsGrid(AgentProvider agent) {
    return GridView.count(
      crossAxisCount: 2,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 10,
      crossAxisSpacing: 10,
      childAspectRatio: 1.55,
      children: [
        StatCard(
          title: 'Processados',
          value: '${agent.stats.totalProcessed}',
          icon: Icons.trending_up_rounded,
          color: AppTheme.accentBlue,
          subtitle: '${agent.queueLength} na fila',
        ),
        StatCard(
          title: 'Taxa de Sucesso',
          value: '${agent.stats.successRate.toStringAsFixed(0)}%',
          icon: Icons.check_circle_rounded,
          color: AppTheme.accentGreen,
          subtitle: '${agent.stats.successCount} leads',
        ),
        StatCard(
          title: 'Revisao Humana',
          value: '${agent.stats.humanReviewCount}',
          icon: Icons.person_search_rounded,
          color: AppTheme.accentPurple,
          subtitle: '${agent.stats.errorCount} erros',
        ),
        StatCard(
          title: 'Valor Total CNC',
          value: 'R\$${_formatValue(agent.stats.totalValueFound)}',
          icon: Icons.attach_money_rounded,
          color: AppTheme.accentGreen,
          subtitle: 'BALDES.xlsx',
        ),
      ],
    );
  }

  Widget _buildVisionPanel(AgentProvider agent) {
    final vs = agent.visionStats;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: AppTheme.accentPurple.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(Icons.visibility_rounded,
                    color: AppTheme.accentPurple, size: 16),
              ),
              const SizedBox(width: 8),
              Text(
                'IA Vision (GPT-4o)',
                style: TextStyle(
                  color: AppTheme.textPrimary,
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const Spacer(),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.accentGreen.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  'ATIVO',
                  style: TextStyle(
                    color: AppTheme.accentGreen,
                    fontSize: 9,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              _VisionStat(
                  label: 'API Calls', value: '${vs.apiCalls}', color: AppTheme.accentBlue),
              _VisionStat(
                  label: 'Tokens', value: '${vs.totalTokens}', color: AppTheme.accentCyan),
              _VisionStat(
                  label: 'Custo', value: '\$${vs.estimatedCost.toStringAsFixed(4)}', color: AppTheme.accentYellow),
              _VisionStat(
                  label: 'Popups', value: '${vs.popupsDetected}', color: AppTheme.accentRed),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildModulesPanel(AgentProvider agent) {
    final modules = agent.moduleStatuses;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.extension_rounded,
                  color: AppTheme.accentCyan, size: 18),
              const SizedBox(width: 8),
              Text(
                'Modulos Python',
                style: TextStyle(
                  color: AppTheme.textPrimary,
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const Spacer(),
              Text(
                '${modules.where((m) => m.isReady).length}/${modules.length} prontos',
                style: TextStyle(
                  color: AppTheme.accentGreen,
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: modules.map((m) => _ModuleChip(module: m)).toList(),
          ),
        ],
      ),
    );
  }

  Widget _buildLogsSection(AgentProvider agent) {
    return Container(
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                Icon(Icons.terminal_rounded,
                    color: AppTheme.accentCyan, size: 18),
                const SizedBox(width: 8),
                Text(
                  'Logs em Tempo Real',
                  style: TextStyle(
                    color: AppTheme.textPrimary,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const Spacer(),
                Text(
                  '${agent.globalLogs.length} registros',
                  style: TextStyle(
                    color: AppTheme.textMuted,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          LogListWidget(logs: agent.globalLogs, maxItems: 15),
        ],
      ),
    );
  }

  String _formatValue(double value) {
    if (value >= 1000) {
      return '${(value / 1000).toStringAsFixed(1)}k';
    }
    return value.toStringAsFixed(0);
  }
}

class _VisionStat extends StatelessWidget {
  final String label;
  final String value;
  final Color color;

  const _VisionStat({
    required this.label,
    required this.value,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        children: [
          Text(
            value,
            style: TextStyle(
              color: color,
              fontSize: 16,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            style: TextStyle(
              color: AppTheme.textMuted,
              fontSize: 9,
            ),
          ),
        ],
      ),
    );
  }
}

class _ModuleChip extends StatelessWidget {
  final ModuleStatus module;

  const _ModuleChip({required this.module});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: module.isReady
            ? AppTheme.accentGreen.withValues(alpha: 0.08)
            : AppTheme.accentRed.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: module.isReady
              ? AppTheme.accentGreen.withValues(alpha: 0.3)
              : AppTheme.accentRed.withValues(alpha: 0.3),
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            module.isReady ? Icons.check_circle_rounded : Icons.error_rounded,
            color: module.isReady ? AppTheme.accentGreen : AppTheme.accentRed,
            size: 12,
          ),
          const SizedBox(width: 4),
          Text(
            module.name,
            style: TextStyle(
              color: AppTheme.textPrimary,
              fontSize: 10,
              fontWeight: FontWeight.w600,
            ),
          ),
          if (module.itemCount > 0) ...[
            const SizedBox(width: 4),
            Text(
              '(${module.itemCount})',
              style: TextStyle(
                color: AppTheme.textMuted,
                fontSize: 9,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _ControlButton extends StatelessWidget {
  final IconData icon;
  final String label;
  final Color color;
  final VoidCallback onTap;

  const _ControlButton({
    required this.icon,
    required this.label,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: color.withValues(alpha: 0.12),
      borderRadius: BorderRadius.circular(10),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(10),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, color: color, size: 18),
              const SizedBox(width: 4),
              Text(
                label,
                style: TextStyle(
                  color: color,
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
