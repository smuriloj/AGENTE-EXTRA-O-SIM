import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/agent_provider.dart';
import '../models/rule_model.dart';
import '../utils/theme.dart';

class RulesScreen extends StatelessWidget {
  const RulesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Consumer<AgentProvider>(
      builder: (context, agent, _) {
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Header
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: AppTheme.accentPurple.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                    color: AppTheme.accentPurple.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.accentPurple.withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(Icons.rule_rounded,
                        color: AppTheme.accentPurple, size: 24),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Motor de Regras',
                          style: TextStyle(
                            color: AppTheme.textPrimary,
                            fontSize: 16,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '${agent.rules.where((r) => r.isActive).length} regras ativas de ${agent.rules.length} (${agent.rules.where((r) => r.isBmgRule).length} BMG)',
                          style: TextStyle(
                            color: AppTheme.textMuted,
                            fontSize: 12,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // Lista de regras
            ...agent.rules.map((rule) => _RuleCard(
                  rule: rule,
                  onToggle: () => agent.toggleRule(rule.id),
                )),
          ],
        );
      },
    );
  }
}

class _RuleCard extends StatelessWidget {
  final RuleModel rule;
  final VoidCallback onToggle;

  const _RuleCard({required this.rule, required this.onToggle});

  @override
  Widget build(BuildContext context) {
    final actionColor = _actionColor(rule.action);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: rule.isActive ? AppTheme.bgCard : AppTheme.bgDark,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: rule.isActive
              ? AppTheme.border
              : AppTheme.border.withValues(alpha: 0.4),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: actionColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(
                  _actionIcon(rule.action),
                  color: rule.isActive
                      ? actionColor
                      : AppTheme.textMuted,
                  size: 18,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      rule.name,
                      style: TextStyle(
                        color: rule.isActive
                            ? AppTheme.textPrimary
                            : AppTheme.textMuted,
                        fontWeight: FontWeight.w600,
                        fontSize: 13,
                      ),
                    ),
                    Text(
                      'Prioridade: ${rule.priority}',
                      style: TextStyle(
                        color: AppTheme.textMuted,
                        fontSize: 10,
                      ),
                    ),
                  ],
                ),
              ),
              Switch(
                value: rule.isActive,
                onChanged: (_) => onToggle(),
                activeTrackColor: AppTheme.accentCyan.withValues(alpha: 0.5),
                thumbColor: WidgetStateProperty.resolveWith((states) {
                  if (states.contains(WidgetState.selected)) {
                    return AppTheme.accentCyan;
                  }
                  return AppTheme.textMuted;
                }),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            rule.description,
            style: TextStyle(
              color: rule.isActive
                  ? AppTheme.textSecondary
                  : AppTheme.textMuted,
              fontSize: 12,
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              // Padrao de trigger
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppTheme.bgDark,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.search_rounded,
                        color: AppTheme.textMuted, size: 12),
                    const SizedBox(width: 4),
                    Text(
                      rule.triggerPattern.length > 30
                          ? '${rule.triggerPattern.substring(0, 30)}...'
                          : rule.triggerPattern,
                      style: TextStyle(
                        color: AppTheme.textMuted,
                        fontSize: 10,
                        fontFamily: 'monospace',
                      ),
                    ),
                  ],
                ),
              ),
              const Spacer(),
              // Acao
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: actionColor.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  rule.action.label,
                  style: TextStyle(
                    color: actionColor,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Color _actionColor(RuleAction action) => switch (action) {
    RuleAction.continueFlow => AppTheme.accentGreen,
    RuleAction.dismiss => AppTheme.textSecondary,
    RuleAction.retry => AppTheme.accentYellow,
    RuleAction.consultAuxSystem => AppTheme.accentBlue,
    RuleAction.markNoOffer => AppTheme.textMuted,
    RuleAction.sendToReview => AppTheme.accentPurple,
    RuleAction.stopAndLog => AppTheme.accentRed,
    RuleAction.takeScreenshot => AppTheme.accentYellow,
    RuleAction.skipStep => AppTheme.textSecondary,
    RuleAction.clickFechar => AppTheme.accentCyan,
    RuleAction.clickConfirmar => AppTheme.accentGreen,
    RuleAction.clickPular => AppTheme.accentBlue,
    RuleAction.clickDesistir => AppTheme.accentRed,
    RuleAction.clickOutside => AppTheme.textSecondary,
  };

  IconData _actionIcon(RuleAction action) => switch (action) {
    RuleAction.continueFlow => Icons.arrow_forward_rounded,
    RuleAction.dismiss => Icons.close_rounded,
    RuleAction.retry => Icons.refresh_rounded,
    RuleAction.consultAuxSystem => Icons.open_in_new_rounded,
    RuleAction.markNoOffer => Icons.money_off_rounded,
    RuleAction.sendToReview => Icons.person_search_rounded,
    RuleAction.stopAndLog => Icons.stop_circle_rounded,
    RuleAction.takeScreenshot => Icons.screenshot_monitor_rounded,
    RuleAction.skipStep => Icons.skip_next_rounded,
    RuleAction.clickFechar => Icons.cancel_outlined,
    RuleAction.clickConfirmar => Icons.check_circle_outline,
    RuleAction.clickPular => Icons.fast_forward_rounded,
    RuleAction.clickDesistir => Icons.exit_to_app_rounded,
    RuleAction.clickOutside => Icons.touch_app_rounded,
  };
}
