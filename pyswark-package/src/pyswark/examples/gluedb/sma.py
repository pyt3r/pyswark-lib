""" used in the gluedb blog post: https://pyt3r.github.io/ """

import importlib.util


def main():

    # connect to a db
    from pyswark.core.io import api
    
    db = api.read( 'pyswark:/data/sma-example.pjson' )

    # view the names
    print( db.getNames( ))

    # get the record
    record = db.get( 'JPM' )
    print( record.body )

    # acquire the model
    contents = record.acquire()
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
    from sqlmodel import Session, select

    sqlDb = db.asSQLModel()  # convert gluedb to sqlmodel
    
    with Session( sqlDb.engine ) as session:
        recordsBefore2026 = session.exec(
            select( sqlDb.RECORD )
            .join( sqlDb.INFO )
            .where( sqlDb.INFO.date_created < '2026-01-01' )).all()

        recordsAfter2026 = session.exec(
            select( sqlDb.RECORD )
            .join( sqlDb.INFO )
            .where( sqlDb.INFO.date_created >= '2026-01-01' )).all()

        print([ r.asModel().info.name for r in recordsBefore2026])
        # ['JPM', 'BAC']
        print([ r.asModel().info.name for r in recordsAfter2026])
        # ['kwargs']
    
    sqlDb.dispose() # dispose the sqlmodel engine to release the connection pool

    # == create a new db ==
    from pyswark.gluedb import db
    from pyswark.core.models import collection, primitive

    db = db.Db()
    db.post( 'pyswark:/data/ohlc-jpm.csv.gz', name=Enum.JPM )
    db.post( 'pyswark:/data/ohlc-bac.csv.gz', name='BAC' )
    db.post( primitive.Int( "60.0" ), name='window' )
    db.post( collection.Dict({ "window": 60 }), name='kwargs' )
    db.delete( 'window' )

    from pyswark.core.io.api import write
    write( db, 'file:./sma-example.pjson' ) if False else None


    # == analytics workflow ==
    db = api.read( 'pyswark:/data/sma-example.pjson' )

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

