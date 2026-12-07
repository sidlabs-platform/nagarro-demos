using System;
using Delivery;
using Xunit;

public class RefundTests
{
    [Fact]
    public void FullRefundPreservesLegacyBehavior()
    {
        var order = new Order("ORD-1", 100m);
        var service = new OrderService();
        service.Refund(order, 100m, "demo", "returned");
        Assert.Equal(100m, order.Refunded);
        var audit = Assert.Single(service.Audit);
        Assert.Equal("ORD-1", audit.OrderId);
        Assert.Equal("demo", audit.Actor);
        Assert.Equal("returned", audit.Reason);
        Assert.Equal(100m, audit.Amount);
    }

    [Fact]
    public void PartialRefundsAccumulateToPaidBalance()
    {
        var order = new Order("ORD-2", 100m);
        var service = new OrderService();
        service.Refund(order, 30.25m, "demo", "partial return");
        service.Refund(order, 69.75m, "demo", "remaining return");
        Assert.Equal(100m, order.Refunded);
        Assert.Equal(2, service.Audit.Count);
        Assert.Throws<ArgumentOutOfRangeException>(() => service.Refund(order, .01m, "demo", "extra"));
        Assert.Equal(2, service.Audit.Count);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-1)]
    [InlineData(101)]
    [InlineData(0.001)]
    public void InvalidRefundDoesNotMutateState(decimal amount)
    {
        var order = new Order("ORD-3", 100m);
        var service = new OrderService();
        Assert.Throws<ArgumentOutOfRangeException>(() => service.Refund(order, amount, "demo", "invalid"));
        Assert.Equal(0m, order.Refunded);
        Assert.Empty(service.Audit);
    }

    [Fact]
    public void NullOrdersAreExplicitlyRejected()
    {
        Assert.Throws<ArgumentNullException>(() => new OrderService().Refund(null!, 1m, "demo", "test"));
        Assert.Throws<ArgumentNullException>(() => new RefundPolicy().CanRefund(null!, 1m));
    }

    [Theory]
    [InlineData("", "reason")]
    [InlineData("actor", "")]
    [InlineData(" ", "reason")]
    public void AuditIdentityRequiredBeforeMutation(string actor, string reason)
    {
        var order = new Order("ORD-4", 100m);
        var service = new OrderService();
        Assert.Throws<ArgumentException>(() => service.Refund(order, 1m, actor, reason));
        Assert.Equal(0m, order.Refunded);
        Assert.Empty(service.Audit);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-10)]
    [InlineData(1.001)]
    public void InvalidPaidAmountsAreRejected(decimal amount)
    {
        Assert.Throws<ArgumentOutOfRangeException>(() => new Order("ORD-5", amount));
    }

    [Fact]
    public void DomainBoundaryAlsoRejectsOverRefund()
    {
        var order = new Order("ORD-6", 1m);
        order.ApplyRefund(.75m);
        Assert.Throws<ArgumentOutOfRangeException>(() => order.ApplyRefund(.26m));
        Assert.Equal(.75m, order.Refunded);
    }

    [Fact]
    public void TrailingDecimalZerosDoNotChangeTheMonetaryValue()
    {
        var order = new Order("ORD-7", 2m);
        var service = new OrderService();
        service.Refund(order, 1.000m, "demo", "valid cents");
        Assert.Equal(1m, order.Refunded);
        Assert.Equal(1m, Assert.Single(service.Audit).Amount);
    }
}
