import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/lead_model.dart';
import '../utils/theme.dart';

class LogListWidget extends StatelessWidget {
  final List<LogEntry> logs;
  final int maxItems;

  const LogListWidget({super.key, required this.logs, this.maxItems = 50});

  @override
  Widget build(BuildContext context) {
    final displayLogs = logs.take(maxItems).toList();
    if (displayLogs.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            children: [
              Icon(Icons.receipt_long_rounded,
                  color: AppTheme.textMuted, size: 48),
              const SizedBox(height: 12),
              Text(
                'Nenhum log ainda',
                style: TextStyle(color: AppTheme.textMuted),
              ),
            ],
          ),
        ),
      );
    }

    return ListView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: displayLogs.length,
      itemBuilder: (context, index) {
        final log = displayLogs[index];
        return _LogTile(log: log);
      },
    );
  }
}

class _LogTile extends StatelessWidget {
  final LogEntry log;
  const _LogTile({required this.log});

  @override
  Widget build(BuildContext context) {
    final timeStr = DateFormat('HH:mm:ss').format(log.timestamp);
    final color = _levelColor(log.level);
    final icon = _levelIcon(log.level);

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        border:
            Border(bottom: BorderSide(color: AppTheme.border, width: 0.5)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            timeStr,
            style: TextStyle(
              color: AppTheme.textMuted,
              fontSize: 11,
              fontFamily: 'monospace',
            ),
          ),
          const SizedBox(width: 8),
          Icon(icon, color: color, size: 14),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              log.message,
              style: TextStyle(
                color: color,
                fontSize: 12,
                fontWeight:
                    log.level == LogLevel.error || log.level == LogLevel.success
                        ? FontWeight.w600
                        : FontWeight.normal,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Color _levelColor(LogLevel level) => switch (level) {
    LogLevel.success => AppTheme.accentGreen,
    LogLevel.warning => AppTheme.accentYellow,
    LogLevel.error => AppTheme.accentRed,
    LogLevel.debug => AppTheme.accentPurple,
    LogLevel.info => AppTheme.accentBlue,
  };

  IconData _levelIcon(LogLevel level) => switch (level) {
    LogLevel.success => Icons.check_circle_outline,
    LogLevel.warning => Icons.warning_amber_rounded,
    LogLevel.error => Icons.error_outline_rounded,
    LogLevel.debug => Icons.bug_report_outlined,
    LogLevel.info => Icons.info_outline_rounded,
  };
}
