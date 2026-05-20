import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:intl/intl.dart';
import '../providers/agent_provider.dart';
import '../models/lead_model.dart';
import '../utils/theme.dart';

class LeadsScreen extends StatefulWidget {
  const LeadsScreen({super.key});

  @override
  State<LeadsScreen> createState() => _LeadsScreenState();
}

class _LeadsScreenState extends State<LeadsScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Consumer<AgentProvider>(
      builder: (context, agent, _) {
        return Column(
          children: [
            // Tab bar
            Container(
              margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
              decoration: BoxDecoration(
                color: AppTheme.bgCard,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppTheme.border),
              ),
              child: TabBar(
                controller: _tabController,
                indicator: BoxDecoration(
                  color: AppTheme.accentCyan.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(10),
                ),
                indicatorSize: TabBarIndicatorSize.tab,
                labelColor: AppTheme.accentCyan,
                unselectedLabelColor: AppTheme.textMuted,
                labelStyle: const TextStyle(
                    fontSize: 12, fontWeight: FontWeight.w600),
                dividerColor: Colors.transparent,
                tabs: [
                  Tab(text: 'Fila (${agent.queueLength})'),
                  Tab(text: 'Processados (${agent.processedLeads.length})'),
                  Tab(text: 'Revisao'),
                ],
              ),
            ),
            const SizedBox(height: 8),
            // Tab content
            Expanded(
              child: TabBarView(
                controller: _tabController,
                children: [
                  _buildLeadList(agent.leadQueue, 'Na Fila'),
                  _buildLeadList(agent.processedLeads, 'Processados'),
                  _buildLeadList(
                    agent.processedLeads
                        .where((l) => l.needsHumanReview)
                        .toList(),
                    'Revisao Humana',
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _buildLeadList(List<LeadModel> leads, String emptyLabel) {
    if (leads.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.inbox_rounded, color: AppTheme.textMuted, size: 48),
            const SizedBox(height: 12),
            Text(
              'Nenhum lead em "$emptyLabel"',
              style: TextStyle(color: AppTheme.textMuted),
            ),
          ],
        ),
      );
    }

    return ListView.builder(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      itemCount: leads.length,
      itemBuilder: (context, index) {
        final lead = leads[index];
        return _LeadCard(lead: lead);
      },
    );
  }
}

class _LeadCard extends StatelessWidget {
  final LeadModel lead;
  const _LeadCard({required this.lead});

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(lead.status);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgCard,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        children: [
          Row(
            children: [
              // Avatar
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Center(
                  child: Text(
                    lead.name.substring(0, 1).toUpperCase(),
                    style: TextStyle(
                      color: color,
                      fontWeight: FontWeight.w700,
                      fontSize: 16,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      lead.name,
                      style: TextStyle(
                        color: AppTheme.textPrimary,
                        fontWeight: FontWeight.w600,
                        fontSize: 14,
                      ),
                    ),
                    const SizedBox(height: 2),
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
              // Status badge
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  lead.status.label,
                  style: TextStyle(
                    color: color,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          if (lead.availableValue != null || lead.errorMessage != null) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: AppTheme.bgDark,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                children: [
                  if (lead.availableValue != null) ...[
                    Icon(Icons.attach_money_rounded,
                        color: AppTheme.accentGreen, size: 16),
                    const SizedBox(width: 4),
                    Text(
                      'R\$ ${lead.availableValue!.toStringAsFixed(2)}',
                      style: TextStyle(
                        color: AppTheme.accentGreen,
                        fontWeight: FontWeight.w700,
                        fontSize: 13,
                      ),
                    ),
                  ],
                  if (lead.errorMessage != null) ...[
                    Icon(Icons.error_outline_rounded,
                        color: AppTheme.accentRed, size: 16),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        lead.errorMessage!,
                        style: TextStyle(
                          color: AppTheme.accentRed,
                          fontSize: 11,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                  const Spacer(),
                  Text(
                    DateFormat('HH:mm').format(lead.updatedAt),
                    style:
                        TextStyle(color: AppTheme.textMuted, fontSize: 10),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Color _statusColor(LeadStatus status) => switch (status) {
    LeadStatus.completed => AppTheme.accentGreen,
    LeadStatus.processing || LeadStatus.simulating => AppTheme.accentCyan,
    LeadStatus.waitingData => AppTheme.accentYellow,
    LeadStatus.error => AppTheme.accentRed,
    LeadStatus.humanReview => AppTheme.accentPurple,
    LeadStatus.noOffer => AppTheme.textMuted,
    LeadStatus.queued => AppTheme.accentBlue,
  };
}
