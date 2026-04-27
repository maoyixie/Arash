#include <optional>
#include "clang/AST/Expr.h"
#include "clang/AST/ExprCXX.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

extern "C" const char clang_analyzerAPIVersionString[];

static bool isMkdtempFamily(const CallEvent &Call)
{
    return Call.isGlobalCFunction("mkdtemp") ||
           Call.isGlobalCFunction("mktemp") ||
           Call.isGlobalCFunction("mkstemp") ||
           Call.isGlobalCFunction("mkstemps");
}

class MkdtempConstArgChecker : public Checker<check::PreCall>
{
    mutable std::unique_ptr<BugType> BT;

    static bool isReadOnlyString(const Expr *E, CheckerContext &C)
    {
        E = E->IgnoreParenImpCasts();

        if (isa<StringLiteral>(E))
            return true;

        if (const auto *DRE = dyn_cast<DeclRefExpr>(E))
        {
            if (const auto *VD = dyn_cast<VarDecl>(DRE->getDecl()))
            {
                if (const Expr *Init = VD->getAnyInitializer())
                {
                    const Expr *PE = Init->IgnoreParenImpCasts();
                    if (isa<StringLiteral>(PE))
                        return true;
                    if (const auto *CS = dyn_cast<CStyleCastExpr>(PE))
                        if (isa<StringLiteral>(CS->getSubExpr()->IgnoreParenImpCasts()))
                            return true;
                }
            }
        }

        if (auto L = C.getState()->getSVal(E, C.getLocationContext()).getAs<loc::MemRegionVal>())
        {
            const MemRegion *R = L->getRegion();
            if (R && isa<GlobalsSpaceRegion>(R->getMemorySpace()))
            {
                const auto *GR = cast<GlobalsSpaceRegion>(R->getMemorySpace());
                if (GR->getKind() ==
                    GlobalsSpaceRegion::GlobalImmutableSpaceRegionKind)
                    return true;
            }
        }
        return false;
    }

public:
    void checkPreCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!isMkdtempFamily(Call))
            return;

        const Expr *ArgE = Call.getArgExpr(0);

        if (!isReadOnlyString(ArgE, C))
            return;

        if (!BT)
            BT = std::make_unique<BugType>(
                this, "mkdtemp with read-only buffer", "Buffer Error");

        ExplodedNode *N = C.generateNonFatalErrorNode();
        if (!N)
            return;

        auto R = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "Argument to mkdtemp-family function must be a writable character "
            "array; passing a string literal (directly or via pointer) causes a "
            "write-to-const crash.",
            N);
        R->addRange(ArgE->getSourceRange());
        C.emitReport(std::move(R));
    }
};

extern "C" void registerMkdtempChecker(CheckerRegistry &registry)
{
    registry.addChecker<MkdtempConstArgChecker>(
        "fuzzer.MkdtempConstArg",
        "Detect mkdtemp / mktemp* called with read-only template buffer", "");
}
