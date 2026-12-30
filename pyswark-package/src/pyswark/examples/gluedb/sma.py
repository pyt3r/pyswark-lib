""" used in the gluedb blog post: https://pyt3r.com/ """

import importlib.util


def main():

    # connect to a db
    from pyswark.core import io
    
    db = io.read( 'pyswark:/data/sma-example.pjson' )

    # view the names
    print( db.names())

    # get the record
    record = db.get( 'JPM' )
    print( record.body )

    # acquire the model
    contents = record.to_model()
    print( type( contents ))

    # extract the data
    JPM = contents.extract()
    print( JPM.head( 2 ))

    # extract the data via string
    JPM = db.extract( "JPM" )

    # extract the data via enum
    Enum = db.enum
    JPM  = db.extract( Enum.JPM )

    # get records by query
    from pyswark.core.models.record_filter import RecordFilter

    before = db.query( where=RecordFilter( created_before='2026-01-01' ))
    after  = db.query( where=RecordFilter( created_after='2026-01-01' ))

    print([ r.info.name for r in before ])  # ['JPM', 'BAC']
    print([ r.info.name for r in after ])   # ['kwargs']

    db.close()

    # == create a new db ==
    from pyswark.gluedb import db
    from pyswark.core.models import wrap

    db = db.Db()
    db.post( 'pyswark:/data/ohlc-jpm.csv.gz', name=Enum.JPM )
    db.post( 'pyswark:/data/ohlc-bac.csv.gz', name='BAC' )
    db.post( wrap( 60 ), name='window' )
    db.post( wrap({ "window": 60 }), name='kwargs' )
    db.delete( 'window' )

    from pyswark.core.io import write
    write( db, 'file:./sma-example.pjson' ) if False else None


    # == analytics workflow ==
    db = io.read( 'pyswark:/data/sma-example.pjson' )

    # extract the data
    Enum   = db.enum
    JPM    = db.extract( Enum.JPM )
    BAC    = db.extract( Enum.BAC )
    kwargs = db.extract( Enum.kwargs )

    # Calculate the simple moving average (SMA)
    JPM_SMA = JPM.rolling( **kwargs ).mean()
    BAC_SMA = BAC.rolling( **kwargs ).mean()

    if (
        importlib.util.find_spec( "holoviews" ) is not None
        and importlib.util.find_spec( "panel" ) is not None
    ):
        plotSMAs( JPM_SMA, BAC_SMA, kwargs )


def plotSMAs( JPM_SMA, BAC_SMA, kwargs ):
    """ """
    import holoviews as hv
    import panel as pn


    # Clean for plotting
    JPM_SMA.index = JPM_SMA.index.astype( 'datetime64[s]' )
    BAC_SMA.index = BAC_SMA.index.astype( 'datetime64[s]' )


    # Enable notebook extension
    hv.extension( 'bokeh' )

    # Create line plots for closing prices using index
    opts ={ 'tools': ['hover'],  }
    label = lambda ticker, kwargs: f'{ticker}(window={kwargs["window"]})'
    plotJPM = hv.Curve( JPM_SMA[ 'Close'], label=label( 'JPM', kwargs )).opts( **opts )
    plotBAC = hv.Curve( BAC_SMA[ 'Close'], label=label( 'BAC', kwargs )).opts( **opts )

    # Combine the plots
    combined_plot = plotJPM * plotBAC

    # Style the plot
    combined_plot.opts(
        width=800,
        height=400,
        title='JPM vs BAC Price SMA',
        xlabel='Date',
        ylabel='Price ($)',
        legend_position='top_right',
        show_grid=True,
    )

    # Convert to Panel object and show
    pn.extension()
    dashboard = pn.Column(
        #pn.pane.Markdown('# JPM vs BAC Stock Price Comparison'),
        combined_plot
    )

    return dashboard

