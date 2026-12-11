"""
分组回测节点

实现因子分组回测的节点
"""
from .base import AnalysisNode
from typing import Dict, Any, Optional, List
import pandas as pd
import numpy as np
import sys
import os

# 添加项目路径
project_path = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, project_path)

from src.analysis.group_backtest import GroupBacktestEngine


class GroupBacktestNode(AnalysisNode):
    """分组回测节点"""

    def __init__(self, node_id: str, name: str, params: Optional[Dict[str, Any]] = None):
        super().__init__(node_id, name, params)

    def _execute_analysis(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """执行分组回测分析"""
        # 获取输入数据
        if 'factor_data' not in input_data:
            raise ValueError("缺少因子数据")

        if 'returns_data' not in input_data:
            raise ValueError("缺少收益率数据")

        factor_data = input_data['factor_data']
        returns_data = input_data['returns_data']

        # 获取参数
        n_groups = self.params.get('n_groups', 10)
        freq = self.params.get('freq', 'monthly')
        commission = self.params.get('commission', 0.00025)
        slippage = self.params.get('slippage', 0.001)

        # 创建分组回测引擎
        engine = GroupBacktestEngine()

        # 运行回测
        result = engine.run_backtest(
            factor_data=factor_data,
            returns_data=returns_data,
            n_groups=n_groups,
            freq=freq,
            commission=commission,
            slippage=slippage
        )

        # 生成报告
        report = engine.generate_report(result)

        # 提取关键指标
        summary = self._extract_summary(result)

        self.outputs = {
            'backtest_result': result,
            'report': report,
            'summary': summary,
            'parameters': {
                'n_groups': n_groups,
                'freq': freq,
                'commission': commission,
                'slippage': slippage
            }
        }

        return self.outputs

    def _extract_summary(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """提取关键指标"""
        summary = {}

        # 分组收益统计
        if 'group_returns' in result['backtest_results']:
            group_returns = result['backtest_results']['group_returns']
            if not group_returns.empty:
                summary['group_cumulative_returns'] = (1 + group_returns).cumprod().iloc[-1].to_dict()
                summary['group_annual_returns'] = (group_returns.mean() * 252).to_dict()

        # 多空策略统计
        if 'performance_summary' in result and 'long_short' in result['performance_summary']:
            ls_stats = result['performance_summary']['long_short']
            summary['long_short'] = ls_stats

        # 单调性测试
        if 'monotonicity_test' in result:
            monotonicity = result['monotonicity_test']
            summary['monotonicity'] = {
                'is_monotonic': monotonicity['is_monotonic'],
                'trend': monotonicity['trend'],
                'correlation': monotonicity['correlation']
            }

        return summary


class GroupBacktestWithVisualizationNode(AnalysisNode):
    """带可视化的分组回测节点"""

    def __init__(self, node_id: str, name: str, params: Optional[Dict[str, Any]] = None):
        super().__init__(node_id, name, params)

    def _execute_analysis(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """执行分组回测分析并生成可视化"""
        # 先执行分组回测
        backtest_node = GroupBacktestNode(self.node_id, self.name, self.params)
        backtest_result = backtest_node.execute(input_data)

        # 生成可视化图表
        visualizations = self._create_visualizations(backtest_result['backtest_result'])

        self.outputs = {
            **backtest_result,
            'visualizations': visualizations
        }

        return self.outputs

    def _create_visualizations(self, backtest_result: Dict[str, Any]) -> Dict[str, Any]:
        """创建可视化图表"""
        from src.analysis.enhanced_performance import PerformanceVisualizer

        visualizer = PerformanceVisualizer()
        visualizations = {}

        # 分组收益曲线
        if 'group_returns' in backtest_result:
            group_returns = backtest_result['group_returns']
            if not group_returns.empty:
                fig, ax = visualizer.plot_group_returns(
                    group_returns,
                    title="分组收益对比"
                )
                visualizations['group_returns_plot'] = {
                    'figure': fig,
                    'axes': ax,
                    'title': '分组收益对比'
                }

        # 多空策略净值曲线
        if 'long_short_returns' in backtest_result:
            ls_returns = backtest_result['long_short_returns']
            if not ls_returns.empty and 'long_short_return' in ls_returns.columns:
                fig, ax = visualizer.plot_nav_curve(
                    ls_returns['long_short_return'],
                    title="多空策略净值曲线"
                )
                visualizations['long_short_nav_plot'] = {
                    'figure': fig,
                    'axes': ax,
                    'title': '多空策略净值曲线'
                }

        return visualizations


class GroupBacktestReportNode(AnalysisNode):
    """分组回测报告节点"""

    def __init__(self, node_id: str, name: str, params: Optional[Dict[str, Any]] = None):
        super().__init__(node_id, name, params)

    def _execute_analysis(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """执行分组回测并生成详细报告"""
        # 先执行分组回测
        backtest_node = GroupBacktestNode(self.node_id, self.name, self.params)
        backtest_result = backtest_node.execute(input_data)

        # 生成详细报告
        detailed_report = self._generate_detailed_report(backtest_result)

        self.outputs = {
            **backtest_result,
            'detailed_report': detailed_report
        }

        return self.outputs

    def _generate_detailed_report(self, backtest_result: Dict[str, Any]) -> str:
        """生成详细报告"""
        result = backtest_result['backtest_result']
        summary = backtest_result['summary']
        parameters = backtest_result['parameters']

        report_lines = []
        report_lines.append("=" * 80)
        report_lines.append(" " * 25 + "因子分组回测详细报告")
        report_lines.append("=" * 80)

        # 参数信息
        report_lines.append("\n[回测参数]")
        report_lines.append(f"  分组数量: {parameters['n_groups']}")
        report_lines.append(f"  调仓频率: {parameters['freq']}")
        report_lines.append(f"  手续费率: {parameters['commission']:.4%}")
        report_lines.append(f"  滑点: {parameters['slippage']:.2%}")

        # 分组收益统计
        if 'group_cumulative_returns' in summary:
            report_lines.append("\n[分组累计收益]")
            for group, ret in summary['group_cumulative_returns'].items():
                report_lines.append(f"  {group}: {ret:.2%}")

        if 'group_annual_returns' in summary:
            report_lines.append("\n[分组年化收益]")
            for group, ret in summary['group_annual_returns'].items():
                report_lines.append(f"  {group}: {ret:.2%}")

        # 多空策略统计
        if 'long_short' in summary:
            ls = summary['long_short']
            report_lines.append("\n[多空策略]")
            report_lines.append(f"  总收益: {ls['total_return']:.2%}")
            report_lines.append(f"  年化收益: {ls['annual_return']:.2%}")
            report_lines.append(f"  夏普比率: {ls['sharpe_ratio']:.4f}")

        # 单调性测试
        if 'monotonicity' in summary:
            mono = summary['monotonicity']
            report_lines.append("\n[单调性检验]")
            report_lines.append(f"  是否单调: {mono['is_monotonic']}")
            report_lines.append(f"  趋势: {mono['trend']}")
            report_lines.append(f"  相关系数: {mono['correlation']:.4f}")

        report_lines.append("\n" + "=" * 80)

        return "\n".join(report_lines)


# 导出节点类
__all__ = [
    'GroupBacktestNode',
    'GroupBacktestWithVisualizationNode',
    'GroupBacktestReportNode'
]
