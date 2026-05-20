import 'package:flutter/material.dart';
import '../models/agent_state.dart';
import '../utils/theme.dart';

class StateFlowWidget extends StatelessWidget {
  final AgentState currentState;

  const StateFlowWidget({super.key, required this.currentState});

  @override
  Widget build(BuildContext context) {
    final states = mainFlowStates;
    final currentIdx = states.indexOf(currentState);

    return Container(
      padding: const EdgeInsets.all(16),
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
              Icon(Icons.account_tree_rounded,
                  color: AppTheme.accentCyan, size: 18),
              const SizedBox(width: 8),
              Text(
                'Fluxo do Agente',
                style: TextStyle(
                  color: AppTheme.textPrimary,
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const Spacer(),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: _stateColor(currentState).withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  currentState.label,
                  style: TextStyle(
                    color: _stateColor(currentState),
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: List.generate(states.length * 2 - 1, (i) {
                if (i.isOdd) {
                  final stateIdx = i ~/ 2;
                  final isPast = currentIdx >= 0 && stateIdx < currentIdx;
                  return Container(
                    width: 20,
                    height: 2,
                    color: isPast
                        ? AppTheme.accentGreen
                        : AppTheme.border,
                  );
                }
                final stateIdx = i ~/ 2;
                final state = states[stateIdx];
                final isCurrent = state == currentState;
                final isPast = currentIdx >= 0 && stateIdx < currentIdx;

                return _StateNode(
                  label: state.label,
                  isCurrent: isCurrent,
                  isPast: isPast,
                  icon: _stateIcon(state),
                );
              }),
            ),
          ),
        ],
      ),
    );
  }

  Color _stateColor(AgentState state) => switch (state) {
    AgentState.idle || AgentState.stopped => AppTheme.textMuted,
    AgentState.handlingError => AppTheme.accentRed,
    AgentState.sendingToReview => AppTheme.accentPurple,
    AgentState.finalizingLead => AppTheme.accentGreen,
    AgentState.paused => AppTheme.accentYellow,
    _ => AppTheme.accentCyan,
  };

  IconData _stateIcon(AgentState state) => switch (state) {
    AgentState.readingLead => Icons.description_outlined,
    AgentState.loggingInMainSystem => Icons.login_rounded,
    AgentState.fillingForm => Icons.edit_note_rounded,
    AgentState.checkingPopup => Icons.notifications_active_rounded,
    AgentState.runningSimulation => Icons.calculate_rounded,
    AgentState.readingResult => Icons.analytics_rounded,
    AgentState.copyingValue => Icons.content_copy_rounded,
    AgentState.registeringValue => Icons.save_rounded,
    AgentState.finalizingLead => Icons.check_circle_rounded,
    _ => Icons.circle_outlined,
  };
}

class _StateNode extends StatelessWidget {
  final String label;
  final bool isCurrent;
  final bool isPast;
  final IconData icon;

  const _StateNode({
    required this.label,
    required this.isCurrent,
    required this.isPast,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    final color = isCurrent
        ? AppTheme.accentCyan
        : isPast
            ? AppTheme.accentGreen
            : AppTheme.textMuted;

    return Column(
      children: [
        AnimatedContainer(
          duration: const Duration(milliseconds: 300),
          width: isCurrent ? 40 : 32,
          height: isCurrent ? 40 : 32,
          decoration: BoxDecoration(
            color: isCurrent
                ? color.withValues(alpha: 0.2)
                : Colors.transparent,
            shape: BoxShape.circle,
            border: Border.all(
              color: color,
              width: isCurrent ? 2.5 : 1.5,
            ),
          ),
          child: Icon(
            isPast ? Icons.check_rounded : icon,
            color: color,
            size: isCurrent ? 20 : 16,
          ),
        ),
        const SizedBox(height: 6),
        SizedBox(
          width: 60,
          child: Text(
            label,
            textAlign: TextAlign.center,
            style: TextStyle(
              color: isCurrent ? AppTheme.textPrimary : color,
              fontSize: 9,
              fontWeight: isCurrent ? FontWeight.w600 : FontWeight.normal,
            ),
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }
}
