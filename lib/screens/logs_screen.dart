import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/agent_provider.dart';
import '../models/lead_model.dart';
import '../utils/theme.dart';
import '../widgets/log_list_widget.dart';

class LogsScreen extends StatefulWidget {
  const LogsScreen({super.key});

  @override
  State<LogsScreen> createState() => _LogsScreenState();
}

class _LogsScreenState extends State<LogsScreen> {
  LogLevel? _filterLevel;

  @override
  Widget build(BuildContext context) {
    return Consumer<AgentProvider>(
      builder: (context, agent, _) {
        final filteredLogs = _filterLevel == null
            ? agent.globalLogs
            : agent.globalLogs
                .where((l) => l.level == _filterLevel)
                .toList();

        return Column(
          children: [
            // Filtros
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    _FilterChip(
                      label: 'Todos',
                      count: agent.globalLogs.length,
                      isSelected: _filterLevel == null,
                      color: AppTheme.accentCyan,
                      onTap: () => setState(() => _filterLevel = null),
                    ),
                    const SizedBox(width: 8),
                    _FilterChip(
                      label: 'Sucesso',
                      count: agent.globalLogs
                          .where((l) => l.level == LogLevel.success)
                          .length,
                      isSelected: _filterLevel == LogLevel.success,
                      color: AppTheme.accentGreen,
                      onTap: () =>
                          setState(() => _filterLevel = LogLevel.success),
                    ),
                    const SizedBox(width: 8),
                    _FilterChip(
                      label: 'Info',
                      count: agent.globalLogs
                          .where((l) => l.level == LogLevel.info)
                          .length,
                      isSelected: _filterLevel == LogLevel.info,
                      color: AppTheme.accentBlue,
                      onTap: () =>
                          setState(() => _filterLevel = LogLevel.info),
                    ),
                    const SizedBox(width: 8),
                    _FilterChip(
                      label: 'Alerta',
                      count: agent.globalLogs
                          .where((l) => l.level == LogLevel.warning)
                          .length,
                      isSelected: _filterLevel == LogLevel.warning,
                      color: AppTheme.accentYellow,
                      onTap: () =>
                          setState(() => _filterLevel = LogLevel.warning),
                    ),
                    const SizedBox(width: 8),
                    _FilterChip(
                      label: 'Erros',
                      count: agent.globalLogs
                          .where((l) => l.level == LogLevel.error)
                          .length,
                      isSelected: _filterLevel == LogLevel.error,
                      color: AppTheme.accentRed,
                      onTap: () =>
                          setState(() => _filterLevel = LogLevel.error),
                    ),
                  ],
                ),
              ),
            ),
            // Lista de logs
            Expanded(
              child: Container(
                margin: const EdgeInsets.symmetric(horizontal: 16),
                decoration: BoxDecoration(
                  color: AppTheme.bgCard,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppTheme.border),
                ),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: filteredLogs.isEmpty
                      ? Center(
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(Icons.receipt_long_rounded,
                                  color: AppTheme.textMuted, size: 48),
                              const SizedBox(height: 12),
                              Text(
                                'Nenhum log encontrado',
                                style:
                                    TextStyle(color: AppTheme.textMuted),
                              ),
                            ],
                          ),
                        )
                      : ListView.builder(
                          itemCount: filteredLogs.length,
                          itemBuilder: (context, index) {
                            return LogListWidget(
                              logs: [filteredLogs[index]],
                              maxItems: 1,
                            );
                          },
                        ),
                ),
              ),
            ),
            const SizedBox(height: 16),
          ],
        );
      },
    );
  }
}

class _FilterChip extends StatelessWidget {
  final String label;
  final int count;
  final bool isSelected;
  final Color color;
  final VoidCallback onTap;

  const _FilterChip({
    required this.label,
    required this.count,
    required this.isSelected,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: isSelected
          ? color.withValues(alpha: 0.15)
          : AppTheme.bgCard,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: isSelected ? color : AppTheme.border,
            ),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                label,
                style: TextStyle(
                  color: isSelected ? color : AppTheme.textMuted,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsets.symmetric(
                    horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: isSelected
                      ? color.withValues(alpha: 0.2)
                      : AppTheme.bgDark,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  '$count',
                  style: TextStyle(
                    color: isSelected ? color : AppTheme.textMuted,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
