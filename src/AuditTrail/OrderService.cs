using System;
using System.Collections.Generic;

namespace Delivery;

public sealed class RefundAudit
{
    public string OrderId { get; }
    public string Actor { get; }
    public string Reason { get; }
    public decimal Amount { get; }

    public RefundAudit(string orderId, string actor, string reason, decimal amount)
    {
        OrderId = orderId;
        Actor = actor;
        Reason = reason;
        Amount = amount;
    }
}

public sealed class OrderService
{
    private readonly RefundPolicy policy = new RefundPolicy();
    private readonly List<RefundAudit> audit = new List<RefundAudit>();
    public IReadOnlyList<RefundAudit> Audit => audit.AsReadOnly();

    public void Refund(Order order, decimal amount, string actor, string reason)
    {
        if (order is null) throw new ArgumentNullException(nameof(order));
        if (string.IsNullOrWhiteSpace(actor)) throw new ArgumentException("Actor is required.", nameof(actor));
        if (string.IsNullOrWhiteSpace(reason)) throw new ArgumentException("Reason is required.", nameof(reason));
        if (!policy.CanRefund(order, amount)) throw new ArgumentOutOfRangeException(nameof(amount));
        order.ApplyRefund(amount);
        audit.Add(new RefundAudit(order.Id, actor, reason, amount));
    }
}
