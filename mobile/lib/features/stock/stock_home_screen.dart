import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/api_sync_service.dart';
import '../../core/theme.dart';
import 'stock_models.dart';
import 'widgets/metal_inventory_tab.dart';
import 'widgets/stock_overview_tab.dart';
import 'widgets/upvc_inventory_tab.dart';

/// Restructured Stock Inventory shell connecting to FastAPI via ApiSyncService.
class StockHomeScreen extends StatefulWidget {
  const StockHomeScreen({super.key});

  @override
  State<StockHomeScreen> createState() => _StockHomeScreenState();
}

class _StockHomeScreenState extends State<StockHomeScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  bool _isLoading = false;
  bool _isSyncing = false;
  String _syncStatus = '3 sheets verified from 1-8-26.xlsx';
  String? _errorMessage;
  String _metalCategoryFilter = 'ALL';

  late StockSnapshot _snapshot;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
    _snapshot = StockSnapshot.fromResponses(
      ApiSyncService.cachedStockSummary,
      ApiSyncService.cachedStockUpvc,
    );
    _fetchLiveStock();
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _fetchLiveStock() async {
    if (!mounted) return;
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final results = await Future.wait([
        ApiSyncService.fetchStockSummary(),
        ApiSyncService.fetchStockUpvc(),
      ]);
      final summary = results[0] as Map<String, dynamic>?;
      final upvc = results[1] as List<Map<String, dynamic>>?;

      if (!mounted) return;
      if (summary == null && upvc == null) {
        setState(() {
          _isLoading = false;
          _errorMessage = 'Offline mode: showing cached stock snapshot';
        });
        return;
      }

      setState(() {
        _snapshot = StockSnapshot.fromResponses(
          summary ?? ApiSyncService.cachedStockSummary,
          upvc ?? ApiSyncService.cachedStockUpvc,
        );
        _isLoading = false;
        _errorMessage = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _errorMessage = 'Using cached snapshot ($e)';
      });
    }
  }

  Future<void> _trigger1ClickSync() async {
    setState(() => _isSyncing = true);
    try {
      final ok = await ApiSyncService.triggerStockSync();
      if (!ok) {
        throw Exception('Sync request failed');
      }
      await _fetchLiveStock();
      if (!mounted) return;
      final now = DateTime.now();
      final timeStr =
          '${now.hour}:${now.minute.toString().padLeft(2, '0')}:${now.second.toString().padLeft(2, '0')}';
      setState(() {
        _isSyncing = false;
        _syncStatus = 'Synced at $timeStr';
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('1-Click Stock Sync completed at $timeStr'),
          backgroundColor: AppColors.green,
          behavior: SnackBarBehavior.floating,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSyncing = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Sync error: $e'),
          backgroundColor: AppColors.red,
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }

  Future<void> _copyStockSummary() async {
    final s = _snapshot;
    final text = [
      'Dura Smart — Yard Stock Summary (${s.filename})',
      'Total Metal: ${formatStockMt(s.totalMetalKg)} (${formatStockKg(s.totalMetalKg)}) • ${s.metalItemCount} sizes',
      'UPVC Roofing: ${formatStockInt(s.upvcPieces)} pcs (~${formatStockInt(s.upvcFootage)} ft)',
      'Accessories: Ridge ${formatStockInt(s.ridgePieces)} | Jhallar ${formatStockInt(s.jhallarPieces)} | Caps ${formatStockInt(s.capsPieces)} | Hira Ridge ${formatStockInt(s.hiraRidgePieces)}',
    ].join('\n');
    await Clipboard.setData(ClipboardData(text: text));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Stock summary copied to clipboard'),
        backgroundColor: AppColors.blue,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  void _openMetalTab(String categoryFilter) {
    setState(() => _metalCategoryFilter = categoryFilter);
    _tabController.animateTo(1);
  }

  void _openUpvcTab() {
    _tabController.animateTo(2);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Stock Inventory'),
        bottom: TabBar(
          controller: _tabController,
          labelColor: AppColors.blue,
          unselectedLabelColor: AppColors.muted,
          indicatorColor: AppColors.blue,
          indicatorWeight: 3,
          labelStyle: const TextStyle(
            fontWeight: FontWeight.w800,
            fontSize: 12,
          ),
          tabs: [
            const Tab(text: 'Overview'),
            Tab(text: 'Metal & Coils (${_snapshot.metalItemCount})'),
            Tab(text: 'UPVC & Items (${_snapshot.upvcItemCount})'),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.copy_rounded, size: 20),
            tooltip: 'Copy Stock Summary',
            onPressed: _copyStockSummary,
          ),
          IconButton(
            icon: _isLoading
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: AppColors.blue,
                    ),
                  )
                : const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh Snapshot',
            onPressed: (_isLoading || _isSyncing) ? null : _fetchLiveStock,
          ),
        ],
      ),
      body: TabBarView(
        controller: _tabController,
        children: [
          StockOverviewTab(
            snapshot: _snapshot,
            isLoading: _isLoading,
            isSyncing: _isSyncing,
            syncStatus: _syncStatus,
            errorMessage: _errorMessage,
            onRefresh: _fetchLiveStock,
            onSyncNow: _trigger1ClickSync,
            onOpenMetal: _openMetalTab,
            onOpenUpvc: _openUpvcTab,
          ),
          MetalInventoryTab(
            snapshot: _snapshot,
            categoryFilter: _metalCategoryFilter,
            onCategoryChanged: (val) =>
                setState(() => _metalCategoryFilter = val),
            onRefresh: _fetchLiveStock,
          ),
          UpvcInventoryTab(
            snapshot: _snapshot,
            onRefresh: _fetchLiveStock,
          ),
        ],
      ),
    );
  }
}
