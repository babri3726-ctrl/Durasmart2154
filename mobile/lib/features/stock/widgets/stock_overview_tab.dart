import 'package:flutter/material.dart';

import '../../../core/theme.dart';
import '../../../core/widgets.dart';
import '../stock_models.dart';

/// Executive Yard Dashboard tab: compact sync strip, tappable hero KPIs,
/// brand distribution, 2x2 accessories grid with expandable colour list,
/// and compact workbook provenance.
class StockOverviewTab extends StatefulWidget {
  const StockOverviewTab({
    super.key,
    required this.snapshot,
    required this.isLoading,
    required this.isSyncing,
    required this.syncStatus,
    this.errorMessage,
    required this.onRefresh,
    required this.onSyncNow,
    required this.onOpenMetal,
    required this.onOpenUpvc,
  });

  final StockSnapshot snapshot;
  final bool isLoading;
  final bool isSyncing;
  final String syncStatus;
  final String? errorMessage;
  final Future<void> Function() onRefresh;
  final VoidCallback onSyncNow;
  final void Function(String categoryFilter) onOpenMetal;
  final VoidCallback onOpenUpvc;

  @override
  State<StockOverviewTab> createState() => _StockOverviewTabState();
}

class _StockOverviewTabState extends State<StockOverviewTab> {
  bool _showAllAccessories = false;

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;

    // Group metal weight by company for the Brand Summary card
    final companyKg = <String, double>{};
    for (final m in snap.allMetalItems) {
      final key = m.company.isEmpty ? 'OTHER' : m.company;
      companyKg[key] = (companyKg[key] ?? 0.0) + m.quantityKg;
    }
    final topCompanies = companyKg.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));

    // UPVC condition breakdown
    final newPcs = snap.upvcRows
        .where((r) => r.stockType == 'new')
        .fold<int>(0, (s, r) => s + r.pieces);
    final oldPcs = snap.upvcRows
        .where((r) => r.stockType == 'old')
        .fold<int>(0, (s, r) => s + r.pieces);
    final wastePcs = snap.upvcRows
        .where((r) => r.stockType == 'waste')
        .fold<int>(0, (s, r) => s + r.pieces);

    return RefreshIndicator(
      onRefresh: widget.onRefresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 28),
        children: [
          if (widget.errorMessage != null)
            Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              decoration: BoxDecoration(
                color: Colors.amber.shade50,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.amber.shade300),
              ),
              child: Row(
                children: [
                  Icon(
                    Icons.cloud_off_rounded,
                    color: Colors.amber.shade800,
                    size: 18,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      widget.errorMessage!,
                      style: TextStyle(
                        color: Colors.amber.shade900,
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // Compact Sync Strip (~64px)
          _buildCompactSyncStrip(snap),
          const SizedBox(height: 14),

          const SectionHeading(
            title: 'Yard Stock Summary',
            subtitle: 'Tap a category to inspect sizes & stock',
          ),
          const SizedBox(height: 10),

          // Tappable Primary Hero Cards
          Row(
            children: [
              Expanded(
                child: _HeroCategoryCard(
                  title: 'Total Metal',
                  primaryValue: formatStockMt(snap.totalMetalKg),
                  secondaryValue: formatStockKg(snap.totalMetalKg),
                  subtitle: '${snap.metalItemCount} active sizes',
                  icon: Icons.precision_manufacturing_rounded,
                  gradient: AppGradients.sales,
                  onTap: () => widget.onOpenMetal('ALL'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _HeroCategoryCard(
                  title: 'UPVC Roofing',
                  primaryValue: '${formatStockInt(snap.upvcPieces)} pcs',
                  secondaryValue: '~${formatStockInt(snap.upvcFootage)} ft',
                  subtitle: '${snap.upvcItemCount} matrix rows',
                  icon: Icons.roofing_rounded,
                  gradient: AppGradients.success,
                  onTap: widget.onOpenUpvc,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),

          // Metal Sub-Category Quick Pills
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: AppColors.line),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Metal Breakdown', style: AppText.heading),
                const SizedBox(height: 10),
                Row(
                  children: [
                    _SubCategoryTile(
                      label: 'Slit Coils',
                      count: snap.steelCoils.length,
                      kg: snap.steelCoils.fold(0.0, (s, e) => s + e.quantityKg),
                      color: AppColors.purple,
                      onTap: () => widget.onOpenMetal('steel-coil'),
                    ),
                    const SizedBox(width: 8),
                    _SubCategoryTile(
                      label: 'Profile',
                      count: snap.profileKanda.length,
                      kg: snap.profileKanda.fold(0.0, (s, e) => s + e.quantityKg),
                      color: AppColors.orange,
                      onTap: () => widget.onOpenMetal('profile-kanda'),
                    ),
                    const SizedBox(width: 8),
                    _SubCategoryTile(
                      label: 'GP Sheet',
                      count: snap.gpSheets.length,
                      kg: snap.gpSheets.fold(0.0, (s, e) => s + e.quantityKg),
                      color: AppColors.blue,
                      onTap: () => widget.onOpenMetal('gp-sheet'),
                    ),
                  ],
                ),
                if (topCompanies.isNotEmpty) ...[
                  const Divider(height: 22),
                  const Text('Top Brands by Weight', style: AppText.caption),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: topCompanies.take(6).map((entry) {
                      final color = metalCompanyColor(entry.key, '');
                      return Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: color.withValues(alpha: 0.08),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: color.withValues(alpha: 0.2)),
                        ),
                        child: Text(
                          '${entry.key}: ${formatStockMt(entry.value, decimals: 1)}',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: color,
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),

          // UPVC Condition Strip (if UPVC rows exist)
          if (snap.upvcRows.isNotEmpty) ...[
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: AppColors.line),
              ),
              child: Row(
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('UPVC Condition Split', style: AppText.heading),
                        SizedBox(height: 2),
                        Text('Standard vs Old vs Waste', style: AppText.caption),
                      ],
                    ),
                  ),
                  _ConditionBadge('New', newPcs, AppColors.green),
                  const SizedBox(width: 6),
                  _ConditionBadge('Old', oldPcs, AppColors.orange),
                  const SizedBox(width: 6),
                  _ConditionBadge('Waste', wastePcs, AppColors.red),
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],

          // Accessories 2x2 Grid (UPVC ITEM)
          _buildAccessoriesCard(snap),
          const SizedBox(height: 12),

          // Compact Verification Footer
          _buildCompactProvenanceFooter(snap),
        ],
      ),
    );
  }

  Widget _buildCompactSyncStrip(StockSnapshot snap) {
    final syncedLabel = snap.syncedAt.isNotEmpty
        ? snap.syncedAt.replaceAll('T', ' ').split('.').first
        : widget.syncStatus;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        gradient: AppGradients.brand,
        borderRadius: BorderRadius.circular(16),
        boxShadow: [
          BoxShadow(
            color: AppColors.blue.withValues(alpha: 0.2),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.18),
              borderRadius: BorderRadius.circular(10),
            ),
            child: const Icon(
              Icons.cloud_done_rounded,
              color: Colors.white,
              size: 20,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  snap.filename,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 13,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  syncedLabel,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: Colors.white,
              foregroundColor: AppColors.blue,
              elevation: 0,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(10),
              ),
            ),
            onPressed: widget.isSyncing ? null : widget.onSyncNow,
            icon: widget.isSyncing
                ? const SizedBox(
                    width: 14,
                    height: 14,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: AppColors.blue,
                    ),
                  )
                : const Icon(Icons.sync_rounded, size: 16),
            label: Text(
              widget.isSyncing ? 'Syncing' : '1-Click Sync Now',
              style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 11),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildAccessoriesCard(StockSnapshot snap) {
    final visibleAccessories = _showAllAccessories
        ? snap.accessories
        : snap.accessories.take(6).toList();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text('Accessories (UPVC ITEM)', style: AppText.heading),
              ),
              StatusChip(
                label: '${formatStockInt(snap.totalAccessoryPieces)} pcs',
                color: AppColors.teal,
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: _AccessoryStatTile(
                  label: 'RIDGE',
                  pieces: snap.ridgePieces,
                  color: AppColors.blue,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _AccessoryStatTile(
                  label: 'JHALLAR',
                  pieces: snap.jhallarPieces,
                  color: AppColors.purple,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: _AccessoryStatTile(
                  label: 'CAPS',
                  pieces: snap.capsPieces,
                  color: AppColors.teal,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _AccessoryStatTile(
                  label: 'HIRA RIDGE',
                  pieces: snap.hiraRidgePieces,
                  color: AppColors.orange,
                ),
              ),
            ],
          ),
          if (snap.accessories.isNotEmpty) ...[
            const Divider(height: 20),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Colour Breakdown', style: AppText.caption),
                if (snap.accessories.length > 6)
                  TextButton(
                    style: TextButton.styleFrom(
                      padding: EdgeInsets.zero,
                      minimumSize: const Size(0, 28),
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    onPressed: () => setState(
                      () => _showAllAccessories = !_showAllAccessories,
                    ),
                    child: Text(
                      _showAllAccessories
                          ? 'Show less'
                          : 'View all (${snap.accessories.length})',
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: visibleAccessories.map((item) {
                return Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.background,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.line),
                  ),
                  child: Text(
                    '${item.label}: ${formatStockInt(item.pieces)}',
                    style: const TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                      color: AppColors.ink,
                    ),
                  ),
                );
              }).toList(),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildCompactProvenanceFooter(StockSnapshot snap) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.line),
      ),
      child: Row(
        children: [
          const Icon(
            Icons.verified_user_rounded,
            color: AppColors.green,
            size: 16,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Verified: ${snap.sheetsRead.join(', ')} • ${snap.itemCount} rows',
              style: const TextStyle(
                fontSize: 11,
                color: AppColors.muted,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _HeroCategoryCard extends StatelessWidget {
  const _HeroCategoryCard({
    required this.title,
    required this.primaryValue,
    required this.secondaryValue,
    required this.subtitle,
    required this.icon,
    required this.gradient,
    required this.onTap,
  });

  final String title;
  final String primaryValue;
  final String secondaryValue;
  final String subtitle;
  final IconData icon;
  final Gradient gradient;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: AppColors.line),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      gradient: gradient,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(icon, color: Colors.white, size: 18),
                  ),
                  const Icon(
                    Icons.arrow_forward_ios_rounded,
                    size: 13,
                    color: AppColors.muted,
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Text(title, style: AppText.caption),
              const SizedBox(height: 2),
              Text(
                primaryValue,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 19,
                  fontWeight: FontWeight.w900,
                  color: AppColors.ink,
                  letterSpacing: -0.4,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                secondaryValue,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: AppColors.blue,
                ),
              ),
              const SizedBox(height: 4),
              Text(subtitle, style: AppText.caption),
            ],
          ),
        ),
      ),
    );
  }
}

class _SubCategoryTile extends StatelessWidget {
  const _SubCategoryTile({
    required this.label,
    required this.count,
    required this.kg,
    required this.color,
    required this.onTap,
  });

  final String label;
  final int count;
  final double kg;
  final Color color;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
          decoration: BoxDecoration(
            color: AppColors.background,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.line),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: color,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                formatStockMt(kg, decimals: 1),
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w900,
                  color: AppColors.ink,
                ),
              ),
              Text('$count items', style: AppText.caption),
            ],
          ),
        ),
      ),
    );
  }
}

class _ConditionBadge extends StatelessWidget {
  const _ConditionBadge(this.label, this.pieces, this.color);

  final String label;
  final int pieces;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        children: [
          Text(
            formatStockInt(pieces),
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w800,
              color: color,
            ),
          ),
          Text(
            label,
            style: TextStyle(
              fontSize: 9,
              fontWeight: FontWeight.w700,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}

class _AccessoryStatTile extends StatelessWidget {
  const _AccessoryStatTile({
    required this.label,
    required this.pieces,
    required this.color,
  });

  final String label;
  final int pieces;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppColors.background,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.line),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Expanded(
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w800,
                color: AppColors.ink,
              ),
            ),
          ),
          Text(
            '${formatStockInt(pieces)} pcs',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w900,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
